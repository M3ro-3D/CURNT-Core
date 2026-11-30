#!/usr/bin/env python3
from datetime import datetime, timezone
from types import SimpleNamespace
from curnt.modules.meshcoretastic.lighting import rule_for_message, command_for
from curnt.lighting.commands import SUPPORTED_LIGHTING_COMMANDS

cfg={"lighting_rules":[
 {"source":"channel:1","enabled":True,"color":"red","priority":100,"overview_seconds":90,"curnt_seconds":180},
 {"source":"direct","enabled":True,"color":"purple","priority":50,"overview_seconds":60,"curnt_seconds":120},
]}
ch=SimpleNamespace(type="channel",channel_id="1",message_id="a",received_at=datetime.now(timezone.utc),timestamp=datetime.now(timezone.utc))
dm=SimpleNamespace(type="direct",channel_id=None,message_id="b",received_at=datetime.now(timezone.utc),timestamp=datetime.now(timezone.utc))
r=rule_for_message(cfg,ch); assert r and r["priority"]==100 and r["color"]=="red"
assert command_for(ch,r,mode="overview")["duration_seconds"]==90
assert command_for(dm,rule_for_message(cfg,dm),mode="curnt")["duration_seconds"]==120
assert "temporary_pulse" in SUPPORTED_LIGHTING_COMMANDS
view=open("curnt/web_setup_view_impl.py",encoding="utf-8").read()
for token in ("Rot","Grün","Blau","Gelb","Weiß","Lila","Türkis","Prio","Nachrichtenkunst"):
 assert token in view, token
screen=open("curnt/screens/curnt_mode.py",encoding="utf-8").read()
assert "render_meshcore_art" in screen and "rotate(90" in screen
runtime=open("curnt/app_runtime.py",encoding="utf-8").read()
assert "_meshcore_lighting_command_for_presentation" in runtime and "_arm_meshcore_lighting" in runtime
print("rc27 MeshCore art/lighting contract: OK")
