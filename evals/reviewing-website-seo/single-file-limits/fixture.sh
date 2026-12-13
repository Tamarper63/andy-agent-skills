#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > about.html <<'FIXTURE'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<link rel="canonical" href="https://www.harborbikes.example/about.html">
</head>
<body>
<h1>About us</h1>
<p>We have rented bikes since 2009.</p>
<a href="/">Home</a>
</body>
</html>
FIXTURE
