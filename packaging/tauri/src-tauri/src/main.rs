// Prevents additional console window on Windows in release
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};
use tauri::{Manager, RunEvent};
use tauri_plugin_updater::UpdaterExt;

struct BackendState(Mutex<Option<Child>>);

fn app_data_dir() -> PathBuf {
    #[cfg(target_os = "windows")]
    {
        if let Ok(appdata) = std::env::var("APPDATA") {
            let p = PathBuf::from(appdata).join("AIWorkroom");
            let _ = std::fs::create_dir_all(&p);
            return p;
        }
    }
    #[cfg(target_os = "macos")]
    {
        if let Ok(home) = std::env::var("HOME") {
            let p = PathBuf::from(home).join("Library").join("Application Support").join("AIWorkroom");
            let _ = std::fs::create_dir_all(&p);
            return p;
        }
    }
    let p = std::env::temp_dir().join("AIWorkroom");
    let _ = std::fs::create_dir_all(&p);
    p
}

fn find_sidecar() -> Option<PathBuf> {
    let exe_dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    let names: &[&str] = if cfg!(target_os = "windows") {
        &[
            "ai-workroom-backend.exe",
            "ai-workroom-backend-x86_64-pc-windows-msvc.exe",
        ]
    } else {
        &[
            "ai-workroom-backend",
            "ai-workroom-backend-aarch64-apple-darwin",
        ]
    };
    for name in names {
        let p1 = exe_dir.join(name);
        if p1.exists() {
            return Some(p1);
        }
        let p2 = exe_dir.join("binaries").join(name);
        if p2.exists() {
            return Some(p2);
        }
    }
    None
}

fn spawn_backend_sidecar() -> Option<Child> {
    let target = find_sidecar()?;
    let data_dir = app_data_dir();
    Command::new(target)
        .env("WORKROOM_HOST", "127.0.0.1")
        .env("WORKROOM_PORT", "4173")
        .env("WORKROOM_DATA_DIR", data_dir)
        .spawn()
        .ok()
}

fn wait_for_backend(addr: &str, timeout: Duration) {
    let start = Instant::now();
    while start.elapsed() < timeout {
        if TcpStream::connect(addr).is_ok() {
            return;
        }
        thread::sleep(Duration::from_millis(180));
    }
}

fn main() {
    let child = spawn_backend_sidecar();
    if child.is_some() {
        wait_for_backend("127.0.0.1:4173", Duration::from_secs(20));
    }
    tauri::Builder::default()
        .manage(BackendState(Mutex::new(child)))
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|app| {
            let handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                if let Ok(updater) = handle.updater() {
                    if let Ok(Some(update)) = updater.check().await {
                        let _ = update.download_and_install(|_, _| {}, || {}).await;
                    }
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building AI Workroom")
        .run(|app_handle, event| {
            if let RunEvent::Exit = event {
                if let Some(state) = app_handle.try_state::<BackendState>() {
                    if let Ok(mut guard) = state.0.lock() {
                        if let Some(mut proc) = guard.take() {
                            let _ = proc.kill();
                        }
                    }
                }
            }
        });
}
