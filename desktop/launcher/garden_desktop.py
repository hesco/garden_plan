"""The Python half of the desktop app: serves your default garden on 127.0.0.1:PORT, or, on a first run, the
Gardens page, to start from a sample or make your own (#352).

The window (desktop/src-tauri) starts this with the port it chose, waits until the port answers,
then shows the pages. It stops this process when the window closes.
"""
import os
import sys

from garden import db, paths, serve


def garden_to_open():
    """The default garden's data folder, or None on a first run: the window then opens on the Gardens page, where the
    gardener starts from a sample or makes their own (#352)."""
    data_folder, workspace, _how = paths.resolve()

    if workspace and os.path.exists(db.db_path(data_folder)):
        return data_folder

    return None


def main(arguments):
    port = int(arguments[0])

    # The Health page checks what the app uses, not a developer's checkout (#533).
    os.environ["GARDEN_DESKTOP_APP"] = "1"

    data_folder = garden_to_open()
    server = serve.make_server(data_folder, port)
    print("garden-desktop: serving %s on http://127.0.0.1:%d/" % (data_folder or "no garden yet", port), flush=True)

    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main(sys.argv[1:])
