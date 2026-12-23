#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::io::{Read, Write};
use std::fs::{self, File};
use std::net::{TcpListener, TcpStream};
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use tauri::plugin::TauriPlugin;
use tauri::{
    LogicalSize, Manager, PhysicalPosition, PhysicalSize, RunEvent, Runtime, Url, WebviewWindow, Window, WindowEvent,
};

const LOCAL_ONLY: &str = "127.0.0.1";
const STARTUP_LIMIT: Duration = Duration::from_secs(60);
const POLL_INTERVAL: Duration = Duration::from_millis(200);
const QUIT_PATH: &str = "/window/quit";
const RESTORE_PATH: &str = "/window/restore";
const SMALLEST_WIDTH: u32 = 200;
const SMALLEST_HEIGHT: u32 = 150;
const SERVER_LOG: &str = "garden-server.log";
const PREVIOUS_SERVER_LOG: &str = "garden-server.previous.log";

#[cfg(not(windows))]
const STARTUP_FAILED: &str = "Your garden did not start. Is python3 (3.11 or newer) installed?";
#[cfg(windows)]
const STARTUP_FAILED: &str = "Your garden did not start. Please tell us what happened (Offering feedback, on the download page).";

struct GardenServer(Mutex<Option<Child>>);

struct GardenPort(u16);

fn free_port() -> u16 {
    TcpListener::bind((LOCAL_ONLY, 0))
        .and_then(|listener| listener.local_addr())
        .map(|address| address.port())
        .unwrap_or(8765)
}

fn server_log(log_folder: &Path) -> Option<(File, File)> {
    fs::create_dir_all(log_folder).ok()?;

    let log_path = log_folder.join(SERVER_LOG);
    let _ = fs::rename(&log_path, log_folder.join(PREVIOUS_SERVER_LOG));

    let for_output = File::create(&log_path).ok()?;
    let for_errors = for_output.try_clone().ok()?;
    Some((for_output, for_errors))
}

fn log_to(command: &mut Command, log_folder: &Path) {
    command
        .env("PYTHONUNBUFFERED", "1")
        .env("GARDEN_SERVER_LOG", log_folder.join(SERVER_LOG));

    if let Some((for_output, for_errors)) = server_log(log_folder) {
        command.stdout(Stdio::from(for_output)).stderr(Stdio::from(for_errors));
    }
}

#[cfg(not(windows))]
fn start_garden_server(python_folder: &Path, home: &Path, log_folder: &Path, port: u16) -> std::io::Result<Child> {
    let mut command = Command::new("python3");
    command
        .arg(python_folder.join("garden_desktop.py"))
        .arg(port.to_string())
        .env("PYTHONPATH", python_folder)
        .current_dir(home);

    log_to(&mut command, log_folder);
    command.spawn()
}

#[cfg(windows)]
fn start_garden_server(python_folder: &Path, home: &Path, log_folder: &Path, port: u16) -> std::io::Result<Child> {
    use std::os::windows::process::CommandExt;

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;

    let mut command = Command::new(python_folder.join("garden-server").join("garden-server.exe"));
    command
        .arg(port.to_string())
        .current_dir(home)
        .creation_flags(CREATE_NO_WINDOW);

    log_to(&mut command, log_folder);
    command.spawn()
}

#[cfg(windows)]
fn end_with_this_window(child: &Child) {
    use std::os::windows::io::AsRawHandle;
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation, SetInformationJobObject,
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    unsafe {
        let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
        if job.is_null() {
            return;
        }

        let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        let limits_set = SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            &limits as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION as *const std::ffi::c_void,
            std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
        );

        if limits_set != 0 {
            AssignProcessToJobObject(job, child.as_raw_handle() as _);
        }
    }
}

#[cfg(not(windows))]
fn end_with_this_window(_child: &Child) {}

fn answers_within(port: u16, limit: Duration) -> bool {
    let started = Instant::now();

    while started.elapsed() < limit {
        if TcpStream::connect((LOCAL_ONLY, port)).is_ok() {
            return true;
        }
        thread::sleep(POLL_INTERVAL);
    }

    false
}

fn show_garden_when_ready(window: WebviewWindow, port: u16) {
    thread::spawn(move || {
        if answers_within(port, STARTUP_LIMIT) {
            report_screens(&window, port);
            let address: Url = format!("http://{}:{}/", LOCAL_ONLY, port)
                .parse()
                .expect("a local address parses");
            let _ = window.navigate(address);
            return;
        }

        let _ = window.eval(
            &format!("document.getElementById('status').textContent = '{}';", STARTUP_FAILED),
        );
    });
}

fn stop_garden_server(app: &tauri::AppHandle) {
    let server = app.state::<GardenServer>();
    let running = server.0.lock().expect("the server lock is not poisoned").take();

    if let Some(mut child) = running {
        let _ = child.kill();
        let _ = child.wait();
    }
}

fn json_text(text: &str) -> String {
    let mut escaped = String::with_capacity(text.len());
    for character in text.chars() {
        match character {
            '"' => escaped.push_str("\\\""),
            '\\' => escaped.push_str("\\\\"),
            control if (control as u32) < 0x20 => escaped.push_str(&format!("\\u{:04x}", control as u32)),
            other => escaped.push(other),
        }
    }
    escaped
}

fn tell_garden(port: u16, method: &str, path: &str, body: &str) {
    let Ok(mut stream) = TcpStream::connect((LOCAL_ONLY, port)) else {
        return;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_secs(2)));

    let request = format!(
        "{} {} HTTP/1.1\r\nHost: {}:{}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\
         Connection: close\r\n\r\n{}",
        method,
        path,
        LOCAL_ONLY,
        port,
        body.len(),
        body
    );
    if stream.write_all(request.as_bytes()).is_ok() {
        let mut answer = Vec::new();
        let _ = stream.read_to_end(&mut answer);
    }
}

fn report_screens(window: &WebviewWindow, port: u16) {
    let names: Vec<String> = window
        .available_monitors()
        .unwrap_or_default()
        .iter()
        .map(|monitor| format!("{{\"name\": \"{}\"}}", json_text(monitor.name().map(String::as_str).unwrap_or(""))))
        .collect();

    tell_garden(port, "PUT", "/api/v1/window/screens", &format!("{{\"screens\": [{}]}}", names.join(", ")));
}

fn record_geometry<R: Runtime>(window: &Window<R>) {
    let Some(port) = window.try_state::<GardenPort>().map(|port| port.0) else {
        return;
    };
    let (Ok(position), Ok(size)) = (window.outer_position(), window.outer_size()) else {
        return;
    };
    let maximized = window.is_maximized().unwrap_or(false);
    let screen = window
        .current_monitor()
        .ok()
        .flatten()
        .and_then(|monitor| monitor.name().cloned())
        .unwrap_or_default();

    let body = format!(
        "{{\"x\": {}, \"y\": {}, \"width\": {}, \"height\": {}, \"maximized\": {}, \"screen\": \"{}\"}}",
        position.x,
        position.y,
        size.width,
        size.height,
        maximized,
        json_text(&screen)
    );
    tell_garden(port, "PUT", "/api/v1/window/geometry", &body);
}

fn restore_geometry<R: Runtime>(window: &Window<R>, url: &Url) {
    let asked: HashMap<String, String> = url
        .query_pairs()
        .map(|(name, value)| (name.into_owned(), value.into_owned()))
        .collect();
    if asked.get("default").map(String::as_str) == Some("1") {
        restore_default_geometry(window);
        return;
    }

    let number = |name: &str| asked.get(name).and_then(|value| value.parse::<i32>().ok());
    let (Some(width), Some(height)) = (number("width"), number("height")) else {
        return;
    };

    let screen = asked.get("screen").cloned().unwrap_or_default();
    let screen_connected = window
        .available_monitors()
        .map(|monitors| monitors.iter().any(|monitor| monitor.name() == Some(&screen)))
        .unwrap_or(false);

    let _ = window.unmaximize();
    let _ = window.set_size(PhysicalSize::new(
        (width.max(0) as u32).max(SMALLEST_WIDTH),
        (height.max(0) as u32).max(SMALLEST_HEIGHT),
    ));
    if !screen_connected {
        return;
    }

    if let (Some(x), Some(y)) = (number("x"), number("y")) {
        let _ = window.set_position(PhysicalPosition::new(x, y));
    }
    if asked.get("maximized").map(String::as_str) == Some("1") {
        let _ = window.maximize();
    }
}

fn restore_default_geometry<R: Runtime>(window: &Window<R>) {
    let _ = window.unmaximize();
    if let Some(starting) = window.app_handle().config().app.windows.first() {
        let _ = window.set_size(LogicalSize::new(starting.width, starting.height));
    }
    let _ = window.center();
}

fn window_paths<R: Runtime>() -> TauriPlugin<R> {
    tauri::plugin::Builder::new("garden-window")
        .on_navigation(|webview, url| {
            if url.path() == QUIT_PATH {
                let window = webview.window();
                thread::spawn(move || {
                    record_geometry(&window);
                    window.app_handle().exit(0);
                });
                return false;
            }
            if url.path() == RESTORE_PATH {
                let window = webview.window();
                let asked = url.clone();
                thread::spawn(move || restore_geometry(&window, &asked));
                return false;
            }
            true
        })
        .build()
}

fn main() {
    tauri::Builder::default()
        .plugin(window_paths())
        .setup(|app| {
            let python_folder = app.path().resource_dir()?.join("python");
            let home = app.path().home_dir()?;
            let log_folder = app.path().app_log_dir()?;
            let port = free_port();

            let child = start_garden_server(&python_folder, &home, &log_folder, port)?;
            end_with_this_window(&child);
            app.manage(GardenServer(Mutex::new(Some(child))));
            app.manage(GardenPort(port));

            let window = app.get_webview_window("main").expect("tauri.conf.json defines the main window");
            show_garden_when_ready(window, port);

            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { .. } = event {
                record_geometry(window);
            }
        })
        .build(tauri::generate_context!())
        .expect("the garden window builds")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                stop_garden_server(app);
            }
        });
}

// ---------------------------------------------------------------------------------------------------------------------
// The window of the garden desktop app (a prototype for the desktop client; Tauri 2).
//
// free_port             asks the system for a free port on 127.0.0.1, so two copies, or another program, never clash.
// server_log            the Python half's messages go to garden-server.log in the app's log folder (Windows:
//                       %LOCALAPPDATA%\io.github.hesco.garden\logs; Linux: ~/.local/share/io.github.hesco.garden/logs),
//                       the run before kept as garden-server.previous.log; GARDEN_SERVER_LOG tells `garden doctor` where.
//                       When the folder can't be made, the messages go where they went before.
// end_with_this_window  on Windows, puts the Python half in a job that Windows ends when the window's process goes,
//                       however it goes (a crash, End task, "Close the program"), so no garden-server.exe is left
//                       holding the installer's files (#366). The job's handle is never closed: the process's end
//                       closes it.
// start_garden_server   runs the Python half in the gardener's home folder, so no stray garden.toml is picked up: on
//                       Linux, garden_desktop.py (in the package's python/ folder) with the system's python3; on
//                       Windows, the frozen garden-server.exe (desktop/build_windows.sh), with no console window.
// answers_within        waits until the Python half answers on its port; a first run makes a garden first.
// show_garden_when_ready
//                       shows "Opening your garden…" (ui/index.html) until then, then the pages of `garden serve`;
//                       if it never answers, says so in the window rather than closing (rule 9: warn, never refuse).
// stop_garden_server    stops the Python half when the window closes.
// window_paths          two addresses the window acts on instead of loading them, on a thread of their own once the
//                       page change is turned down: resizing inside the navigation handler can freeze the window on
//                       Windows ("Not Responding", #483). So a page needs no permission to ask:
//                       /window/quit (Ctrl-Q, #482) records the window's size and place, then exits (which stops the
//                       Python half too); /window/restore (#483) puts back the size, and the place only when that
//                       screen is connected now (never off screen); /window/restore?default=1 gives the window its
//                       starting size from tauri.conf.json, centered on the screen it's on (restore_default_geometry).
// record_geometry       the window's size, place, maximized and screen, to the Python half (PUT /api/v1/window/geometry),
//                       on a clean close: the close button or Ctrl-Q. A crash records nothing.
// report_screens        the screens connected now (PUT /api/v1/window/screens), so the offer can say when one is gone.
// tell_garden           one small HTTP request to the Python half on 127.0.0.1, with no extra crates.
