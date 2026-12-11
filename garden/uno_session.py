"""A private headless LibreOffice for one garden command (the approach the legacy report builder took).

Only `garden sheet template` needs this (and `sheet build --writer uno`); everything else in garden works without LibreOffice."""
import os, shutil, socket, subprocess, tempfile, time
from .db import GardenError


def available():
    """True when LibreOffice and its Python bridge are both installed (`garden sheet build` can use either writer)."""
    try:
        _require()
    except GardenError:
        return False
    return True


def _require():
    if not shutil.which("soffice"):
        raise GardenError("soffice not found: install libreoffice-calc (sudo apt install libreoffice-calc python3-uno)")
    try:
        import uno  # noqa: F401
    except ImportError:
        raise GardenError("python3 cannot import 'uno': install python3-uno, and use the system python3 or a venv "
                          "made with --system-site-packages")


def _free_port():
    s = socket.socket()
    s.bind(("localhost", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Office:
    """with Office() as lo: doc = lo.load(path); ... lo.save(doc, path)"""

    def __enter__(self):
        _require()
        import uno
        self.port = _free_port()
        self.profile = tempfile.mkdtemp(prefix="garden_lo_profile_")
        self.proc = subprocess.Popen(
            ["soffice", "-env:UserInstallation=file://" + self.profile, "--headless", "--invisible", "--norestore",
             "--nologo", "--accept=socket,host=localhost,port=%d;urp;" % self.port],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ctx = uno.getComponentContext()
        res = ctx.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", ctx)
        url = "uno:socket,host=localhost,port=%d;urp;StarOffice.ComponentContext" % self.port
        last = None
        for _ in range(120):
            try:
                rctx = res.resolve(url)
                self.desktop = rctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", rctx)
                break
            except Exception as e:      # not listening yet
                last = e
                time.sleep(0.5)
        else:
            self.__exit__(None, None, None)
            raise GardenError("LibreOffice did not start (%s)" % last)
        os.environ["GARDEN_UNO_PORT"] = str(self.port)   # for legacy scripts run from here
        return self

    def __exit__(self, *exc):
        try:
            if getattr(self, "desktop", None) is not None:
                self.desktop.terminate()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=20)
        except Exception:
            self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)
        return False

    @staticmethod
    def pv(name, value):
        import uno
        p = uno.createUnoStruct("com.sun.star.beans.PropertyValue")
        p.Name, p.Value = name, value
        return p

    def load(self, path):
        import uno
        doc = self.desktop.loadComponentFromURL(uno.systemPathToFileUrl(os.path.abspath(path)), "_blank", 0,
                                                (self.pv("Hidden", True), self.pv("UpdateDocMode", 0)))
        if doc is None:
            raise GardenError("LibreOffice could not open %s (damaged file, or a stale .~lock file?)" % path)
        return doc

    def save(self, doc, path):
        import uno
        doc.storeToURL(uno.systemPathToFileUrl(os.path.abspath(path)), (self.pv("FilterName", "calc8"),))
