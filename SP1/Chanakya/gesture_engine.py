"""
Chanakya – Gesture Engine (Fixed: Pinch Volume + Pointing Next/Prev)
"""
import os, cv2
import numpy as np
from dataclasses import dataclass, field
from typing import Optional, Tuple, List
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode
import config

WRIST=0; THUMB_CMC,THUMB_MCP,THUMB_IP,THUMB_TIP=1,2,3,4
INDEX_MCP,INDEX_PIP,INDEX_DIP,INDEX_TIP=5,6,7,8
MIDDLE_MCP,MIDDLE_PIP,MIDDLE_DIP,MIDDLE_TIP=9,10,11,12
RING_MCP,RING_PIP,RING_DIP,RING_TIP=13,14,15,16
PINKY_MCP,PINKY_PIP,PINKY_DIP,PINKY_TIP=17,18,19,20
MODEL_PATH=os.path.join(os.path.dirname(os.path.abspath(__file__)),"hand_landmarker.task")

HAND_CONNECTIONS=[(0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),
 (5,9),(9,10),(10,11),(11,12),(9,13),(13,14),(14,15),(15,16),
 (13,17),(17,18),(18,19),(19,20),(0,17)]

@dataclass
class GestureResult:
    gesture:str="NONE"; confidence:float=0.0
    handedness:str="Right"; landmarks:list=field(default_factory=list)

class GestureEngine:
    def __init__(self):
        base=mp_python.BaseOptions(model_asset_path=MODEL_PATH)
        opts=HandLandmarkerOptions(base_options=base,
            running_mode=RunningMode.IMAGE,
            num_hands=config.MP_MAX_NUM_HANDS,
            min_hand_detection_confidence=config.MP_MIN_DETECTION_CONFIDENCE,
            min_hand_presence_confidence=config.MP_MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=config.MP_MIN_TRACKING_CONFIDENCE)
        self._det=HandLandmarker.create_from_options(opts)

    def process(self, frame:np.ndarray)->Tuple[GestureResult,np.ndarray]:
        ann=frame.copy()
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
        mp_img=mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb)
        res=self._det.detect(mp_img)
        if not res.hand_landmarks:
            return GestureResult(),ann
        lm=res.hand_landmarks[0]
        hnd="Right"
        if res.handedness: hnd=res.handedness[0][0].category_name
        self._draw_skeleton(ann,lm,frame.shape)
        h,w=frame.shape[:2]
        xs=[int(l.x*w) for l in lm]; ys=[int(l.y*h) for l in lm]
        x1,x2=max(0,min(xs)-20),min(w,max(xs)+20)
        y1,y2=max(0,min(ys)-20),min(h,max(ys)+20)
        cv2.rectangle(ann,(x1,y1),(x2,y2),config.C["bbox"],2,cv2.LINE_AA)
        result=self._classify(lm,hnd)
        cv2.putText(ann,f"{result.gesture.replace('_',' ')}  {result.confidence:.0%}",
            (x1,max(18,y1-8)),cv2.FONT_HERSHEY_SIMPLEX,0.55,config.C["gold_bright"],2,cv2.LINE_AA)
        return result,ann

    def release(self): self._det.close()

    def _classify(self,lm,hnd)->GestureResult:
        f=self._fingers(lm,hnd)
        cands:List[Tuple[str,float]]=[]

        # ── Peace → Play/Pause
        sc=self._peace(f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("PLAY_PAUSE",sc))

        # ── Thumbs Up → Like
        sc=self._thumbs_up(lm,f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("LIKE_SONG",sc))

        # ── Thumbs Down → Unlike
        sc=self._thumbs_down(lm,f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("UNLIKE_SONG",sc))

        # ── Shaka → Shuffle
        sc=self._shaka(f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("TOGGLE_SHUFFLE",sc))

        # ── Point RIGHT → Next Track
        sc=self._point_right(lm,f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("NEXT_TRACK",sc))

        # ── Point LEFT → Prev Track
        sc=self._point_left(lm,f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("PREV_TRACK",sc))

        # ── Pinch IN → Volume Down
        sc=self._pinch_in(lm,f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("VOLUME_DOWN",sc))

        # ── Pinch OUT → Volume Up
        sc=self._pinch_out(lm,f)
        if sc>=config.GESTURE_CONFIDENCE_THRESHOLD: cands.append(("VOLUME_UP",sc))

        if not cands: return GestureResult("NONE",0.0,hnd,lm)
        best=max(cands,key=lambda x:x[1])
        return GestureResult(best[0],best[1],hnd,lm)

    def _fingers(self,lm,hnd)->dict:
        idx=lm[INDEX_TIP].y<lm[INDEX_PIP].y
        mid=lm[MIDDLE_TIP].y<lm[MIDDLE_PIP].y
        rng=lm[RING_TIP].y<lm[RING_PIP].y
        pnk=lm[PINKY_TIP].y<lm[PINKY_PIP].y
        thb=lm[THUMB_TIP].x<lm[THUMB_IP].x if hnd=="Right" else lm[THUMB_TIP].x>lm[THUMB_IP].x
        return {"thumb":thb,"index":idx,"middle":mid,"ring":rng,"pinky":pnk}

    def _peace(self,f)->float:
        s=0.0
        if f["index"]:    s+=0.30
        if f["middle"]:   s+=0.30
        if not f["ring"]: s+=0.20
        if not f["pinky"]:s+=0.10
        if not f["thumb"]:s+=0.10
        return s

    def _thumbs_up(self,lm,f)->float:
        s=0.0
        if lm[THUMB_TIP].y<lm[WRIST].y-0.05: s+=0.40
        if not f["index"]:  s+=0.15
        if not f["middle"]: s+=0.15
        if not f["ring"]:   s+=0.15
        if not f["pinky"]:  s+=0.15
        return s

    def _thumbs_down(self,lm,f)->float:
        s=0.0
        if lm[THUMB_TIP].y>lm[WRIST].y+0.05: s+=0.40
        if not f["index"]:  s+=0.15
        if not f["middle"]: s+=0.15
        if not f["ring"]:   s+=0.15
        if not f["pinky"]:  s+=0.15
        return s

    def _shaka(self,f)->float:
        s=0.0
        if f["thumb"]:      s+=0.35
        if f["pinky"]:      s+=0.35
        if not f["index"]:  s+=0.10
        if not f["middle"]: s+=0.10
        if not f["ring"]:   s+=0.10
        return s

    def _point_right(self,lm,f)->float:
        """Index pointing right (tip far right of MCP) = Next Track"""
        if not f["index"]: return 0.0
        if f["middle"] or f["ring"] or f["pinky"]: return 0.0
        offset=lm[INDEX_TIP].x-lm[INDEX_MCP].x
        if offset>0.12: return 0.92
        if offset>0.08: return 0.82
        return 0.0

    def _point_left(self,lm,f)->float:
        """Index pointing left (tip far left of MCP) = Prev Track"""
        if not f["index"]: return 0.0
        if f["middle"] or f["ring"] or f["pinky"]: return 0.0
        offset=lm[INDEX_MCP].x-lm[INDEX_TIP].x
        if offset>0.12: return 0.92
        if offset>0.08: return 0.82
        return 0.0

    def _pinch_in(self,lm,f)->float:
        """Thumb + index tips very close = Pinch In = Volume Down"""
        dx=lm[THUMB_TIP].x-lm[INDEX_TIP].x
        dy=lm[THUMB_TIP].y-lm[INDEX_TIP].y
        dist=(dx*dx+dy*dy)**0.5
        if dist>0.07: return 0.0
        # Must not be a fist (index should be somewhat out)
        if not f["index"] and not f["thumb"]: return 0.0
        if dist<0.04: return 0.90
        if dist<0.06: return 0.83
        return 0.77

    def _pinch_out(self,lm,f)->float:
        """Thumb + index far apart, others curled = Pinch Out = Volume Up"""
        dx=lm[THUMB_TIP].x-lm[INDEX_TIP].x
        dy=lm[THUMB_TIP].y-lm[INDEX_TIP].y
        dist=(dx*dx+dy*dy)**0.5
        if dist<0.13: return 0.0
        s=0.0
        if dist>0.20: s+=0.45
        elif dist>0.16: s+=0.35
        elif dist>0.13: s+=0.27
        if not f["middle"]: s+=0.20
        if not f["ring"]:   s+=0.18
        if not f["pinky"]:  s+=0.17
        return s

    def _draw_skeleton(self,frame,lm_norm,shape):
        h,w=shape[:2]
        pts=[(int(l.x*w),int(l.y*h)) for l in lm_norm]
        for s,e in HAND_CONNECTIONS:
            cv2.line(frame,pts[s],pts[e],config.C["skeleton"],2,cv2.LINE_AA)
        tips={4,8,12,16,20}
        for i,pt in enumerate(pts):
            r=7 if i in tips else 4
            cv2.circle(frame,pt,r,config.C["gold"],-1)
            cv2.circle(frame,pt,r+1,config.C["gold_bright"],1,cv2.LINE_AA)
