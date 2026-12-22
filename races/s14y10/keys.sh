# S14y10: s14y7 + one s14y9 key at a time, s14y9 - one key at a time, then the new tail key
Y7=s14y7; WE=+pd.wide_entry=1+pd.we_r_out_m=1.0+pd.we_max_off_m=0.02+pd.we_inside=-1
PYTHONPATH=. .venv/Scripts/python.exe races/s14y10/score.py $Y7 $Y7+det.dash_turn=true $Y7+det.dash_elbow=60 $Y7+det.far_sat=1.6 $Y7+edge.off_lat=1.5 $Y7$WE \
 $Y7+det.dash_elbow=60+det.far_sat=1.6 s14y9 s14y9+det.dash_turn=false s14y9+det.dash_elbow=0 s14y9+det.far_sat=0 s14y9+edge.off_lat=0 s14y9+pd.wide_entry=0 \
 s14y9+det.dash_tail_half=0.05 s14y9+det.dash_tail_half=0.08 s14y9+det.dash_tail_half=0.1 s14y9+det.dash_tail_half=0.12 --live
