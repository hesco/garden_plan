#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::{TcpListener, TcpStream};
use std::path::Path;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, Url, WebviewWindow};

const LOCAL_ONLY: &str = "127.0.0.1";
const STARTUP_LIMIT: Duration = Duration::from_secs(60);
const POLL_INTERVAL: Duration = Duration::from_millis(200);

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

#[cfg(not(windows))]
fn start_garden_server(python_folder: &Path, home: &Path, port: u16) -> std::io::Result<Child> {
    Command::new("python3")
        .arg(python_folder.join("garden_desktop.py"))
        .arg(port.to_string())
        .env("PYTHONPATH", python_folder)
        .current_dir(home)
        .spawn()
}

#[cfg(windows)]
fn start_garden_server(python_folder: &Path, home: &Path, port: u16) -> std::io::Result<Child> {
    use std::os::windows::process::CommandExt;

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;

    Command::new(python_folder.join("garden-server").join("garden-server.exe"))
        .arg(port.to_string())
        .current_dir(home)
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
}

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

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let python_folder = app.path().resource_dir()?.join("python");
            let home = app.path().home_dir()?;
            let port = free_port();

            let child = start_garden_server(&python_folder, &home, port)?;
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
// start_garden_server   runs the Python half in the gardener's home folder, so no stray garden.toml is picked up: on
//                       Linux, garden_desktop.py (in the package's python/ folder) with the system's python3; on
//                       Windows, the frozen garden-server.exe (desktop/build_windows.sh), with no console window.
// answers_within        waits until the Python half answers on its port; a first run makes a garden first.
// show_garden_when_ready
//                       shows "Opening your garden…" (ui/index.html) until then, then the pages of `garden serve`;
//                       if it never answers, says so in the window rather than closing (rule 9: warn, never refuse).
// stop_garden_server    stops the Python half when the window closes.
