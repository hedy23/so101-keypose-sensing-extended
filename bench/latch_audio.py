"""Simulated detent sounds mixed into the existing 48 kHz contact microphone."""
import numpy as np
from PIL import Image
from sensors import AUDIO_HZ,AudioMic

class LatchMic(AudioMic):
    def __init__(self,model,seed,grade):
        super().__init__(model,seed)
        self.grade=grade
        self.bank=np.zeros((round(1.5*AUDIO_HZ/self.count),self.count),dtype=np.float32)
        self.pos=0
        self.played=0
    def sample_step(self,data,shell_events=()):
        block=super().sample_step(data,shell_events)
        t0=self.grade.insert_s
        if t0 is not None:
            delays=(0.,) if self.grade.goal["manual_lock"] else (0.,.120)
            for i,delay in enumerate(delays):
                age=data.time-t0-delay
                if age< -1e-8 or age>.100:continue
                self.played=max(self.played,i+1)
                t=max(age,0.)+self.u
                distance=max(.08,np.linalg.norm(data.xpos[self.grade.socket]-data.site("mic_capsule").xpos))
                hit=(.115*.34/distance)*np.exp(-t/.013)*(
                    np.sin(2*np.pi*6000*t)+.75*np.sin(2*np.pi*9000*t))
                block=np.clip(block+hit,-1.,1.).astype(np.float32)
        self.bank[self.pos]=block
        self.pos=(self.pos+1)%len(self.bank)
        return block
    def waveform(self):
        return np.concatenate((self.bank[self.pos:],self.bank[:self.pos])).ravel()
    def render(self,path):
        # Observation length is independent of the 0.25 s simulator sampling period.
        chunks=np.lib.stride_tricks.sliding_window_view(self.waveform(),512)[::128]
        spect=np.abs(np.fft.rfft(chunks*np.hanning(512),axis=-1)).T/128
        db=20*np.log10(np.maximum(spect,1e-8))
        Image.fromarray(np.uint8(np.clip((db[::-1]+100)/100,0,1)*255)).save(path)

def count_clicks(path):
    """Control policy only. Read the SAME spectrogram available to the model."""
    with Image.open(path) as im:
        a=np.asarray(im.convert("L"))[::-1]
    active=(a[64]>163)&(a[96]>158)
    peaks=np.flatnonzero(active)
    if not len(peaks):return 0
    return 1+int((np.diff(peaks)>15).sum())
