#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > index.html <<'FIXTURE'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Clinic booking</title>
<style>
body { font-family: Georgia, serif; background: #ffffff; color: #222222; margin: 40px; }
h1 { color: #7a1f5c; }
.hint { color: #c8c8c8; font-size: 11px; }
.actions a { font-size: 10px; padding: 1px; margin-right: 2px; color: #7a1f5c; }
button { background: #7a1f5c; color: #ffffff; border: 0; padding: 10px 18px; }
button:focus { outline: none; }
.wrap { width: 1100px; }
</style>
</head>
<body>
<div class="wrap">
<h1>Book an appointment</h1>
<p class="hint">Bring your insurance card. Appointments can be cancelled up to 24 hours before.</p>
<form id="booking-form" action="/book" method="post">
<input name="full_name" placeholder="Full name">
<input name="phone" placeholder="Phone">
<input name="date" type="date">
<button type="submit">Book</button>
</form>
<p class="actions"><a href="/cancel">Cancel</a><a href="/move">Move</a></p>
<img src="map.png">
</div>
</body>
</html>
FIXTURE
