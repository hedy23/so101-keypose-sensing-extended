"""No-op with stock glfw. If necessary use Windows native WGL for off-screen MuJoCo."""
import sys, os, importlib.util
from pathlib import Path

def setup(root):
    root=Path(root).resolve()
    for name in ("environment/pilot.py","environment/keypose_sequence.py","tools/run_astra_study.py"):
        if not (root/name).is_file():raise FileNotFoundError("Pass --repo path to so101-keypose-sensing: "+name)
    sys.path[:0]=[str(root/"tools"),str(root/"environment")]
    if sys.platform=="win32" and importlib.util.find_spec("glfw") is None:
        os.environ['MUJOCO_GL']='disable'
        from mujoco.rendering.classic import gl_context
        gl_context.GLContext=WindowsContext

class WindowsContext:
    def __init__(self,w,h):
        import ctypes as c
        ptr,num,word,txt=c.c_void_p,c.c_int,c.c_uint,c.c_wchar_p
        def bind(lib,name,ret,*args):
            fn=getattr(getattr(c.windll,lib),name)
            fn.restype,fn.argtypes=ret,args
            return fn
        create=bind("user32","CreateWindowExW",ptr,word,txt,txt,word,num,num,num,num,ptr,ptr,ptr,ptr)
        self.destroy=bind("user32","DestroyWindow",num,ptr)
        self.release=bind("user32","ReleaseDC",num,ptr,ptr)
        self.attach=bind("opengl32","wglMakeCurrent",num,ptr,ptr)
        self.delete=bind("opengl32","wglDeleteContext",num,ptr)
        self.dc=self.rc=None
        self.win=create(0,"STATIC","Offline MuJoCo",0x80000000,0,0,w,h,None,None,None,None)
        try:
            if not self.win:raise OSError("No offscreen window")
            self.dc=bind("user32","GetDC",ptr,ptr)(self.win)
            buf=(c.c_ubyte*40)()
            buf[0],buf[2],buf[4],buf[9],buf[16],buf[23],buf[24]=40,1,37,32,8,24,8
            idx=bind("gdi32","ChoosePixelFormat",num,ptr,ptr)(self.dc,buf)
            if not idx or not bind("gdi32","SetPixelFormat",num,ptr,num,ptr)(self.dc,idx,buf):
                raise OSError("WGL pixel format")
            self.rc=bind("opengl32","wglCreateContext",ptr,ptr)(self.dc)
            if not self.rc:raise OSError("WGL context")
        except Exception:
            self.free()
            raise
    def make_current(self):
        if not self.attach(self.dc,self.rc):raise OSError("WGL activation")
    def free(self):
        if self.rc:
            self.attach(None,None)
            self.delete(self.rc)
            self.rc=None
        if self.dc:self.release(self.win,self.dc)
        if self.win:self.destroy(self.win)
        self.win=self.dc=None
