#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::fs::{self, File};
use std::net::{TcpListener, TcpStream};
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use tauri::plugin::TauriPlugin;
use tauri::{Manager, RunEvent, Runtime, Url, WebviewWindow};

const LOCAL_ONLY: &str = "127.0.0.1";
const STARTUP_LIMIT: Duration = Duration::from_secs(60);
const POLL_INTERVAL: Duration = Duration::from_millis(200);
const QUIT_PATH: &str = "/window/quit";
const SERVER_LOG: &str = "garden-server.log";
const PREVIOUS_SERVER_LOG: &str = "garden-server.previous.log";

#[cfg(not(windows))]
const STARTUP_FAILED: &str = "Your garden did not start. Is python3 (3.11 or newer) installed?";
#[cfg(windows)]
const STARTUP_FAILED: &str = "Your garden did not start. Please tell us what happened (Offering feedback, on the download page).";

struct GardenServer(Mutex<Option<Child>>);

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

fn quit_when_asked<R: Runtime>() -> TauriPlugin<R> {
    tauri::plugin::Builder::new("garden-window")
        .on_navigation(|webview, url| {
            if url.path() == QUIT_PATH {
                webview.app_handle().exit(0);
                return false;
            }
            true
        })
        .build()
}

fn main() {
    tauri::Builder::default()
        .plugin(quit_when_asked())
        .setup(|app| {
            let python_folder = app.path().resource_dir()?.join("python");
            let home = app.path().home_dir()?;
            let log_folder = app.path().app_log_dir()?;
            let port = free_port();

            let child = start_garden_server(&python_folder, &home, &log_folder, port)?;
            end_with_this_window(&child);
            app.manage(GardenServer(Mutex::new(Some(child))));

            let window = app.get_webview_window("main").expect("tauri.conf.json defines the main window");
            show_garden_when_ready(window, port);

            Ok(())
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
// quit_when_asked       Ctrl-Q (#482): the page goes to /window/quit, and the window exits instead of loading it (the
//                       exit stops the Python half too); a page needs no permission to ask this.
