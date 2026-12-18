# macOS

Only screenshot baselines live here (`baselines/`, recorded by `../0002_screenshots.t` on a Mac).

The app's own window can't be driven on macOS: Tauri's WebDriver server (tauri-driver) works on Linux and Windows, and macOS has no WebDriver for WKWebView, the web view a Tauri app uses there. Check the window by hand: open the app, see that it's titled Garden and shows the Plan page.
