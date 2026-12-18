"""List audio devices:  python -m app.devices"""
import sounddevice as sd

for i, d in enumerate(sd.query_devices()):
    kind = ("IN " if d["max_input_channels"] else "") + ("OUT" if d["max_output_channels"] else "")
    print(f"{i:3d}  {kind:6s} {d['name']}")
