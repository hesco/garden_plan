"""The Python half of the desktop app: makes a garden on first run, then serves it on 127.0.0.1:PORT.

The window (desktop/src-tauri) starts this with the port it chose, waits until the port answers,
then shows the pages. It stops this process when the window closes.
"""
import os
import sys

from garden import cli, db, paths, serve


def first_garden_if_none():
    """Make the default garden when there is none yet, so a first run opens on a plan, not an error."""
    data_folder, workspace, _how = paths.resolve()

    if workspace and os.path.exists(db.db_path(data_folder)):
        return data_folder

    print("garden-desktop: no garden yet; making one with `garden init --yes`", flush=True)
    cli.main(["init", "--yes"])

    data_folder, _workspace, _how = paths.resolve()
    return data_folder


def main(arguments):
    port = int(arguments[0])

    data_folder = first_garden_if_none()
    server = serve.make_server(data_folder, port)
    print("garden-desktop: serving %s on http://127.0.0.1:%d/" % (data_folder, port), flush=True)

    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main(sys.argv[1:])
