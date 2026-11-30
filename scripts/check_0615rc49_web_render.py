#!/usr/bin/env python3
from curnt.web_setup_view_impl import render_page

data={"local":{"timezone":"Europe/Berlin","language":"de"},"modules":{"meshcoretastic":{"enabled":False}}}
for page in ("start","apps","display","device"):
    rendered=render_page(data=data, active_page=page, csrf_token="test", username="test")
    assert "<html" in rendered.lower(), page
print("rc49 real web render: OK")
