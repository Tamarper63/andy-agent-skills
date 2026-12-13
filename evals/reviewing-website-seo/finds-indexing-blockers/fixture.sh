#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > index.html <<'FIXTURE'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Harbor Bikes | Bike rental in Haifa</title>
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="https://staging.harborbikes.example/">
</head>
<body>
<h1>Bike rental in Haifa</h1>
<p>City and mountain bikes by the hour or the day.</p>
<nav><a href="/prices.html">Prices</a></nav>
</body>
</html>
FIXTURE
cat > prices.html <<'FIXTURE'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<link rel="canonical" href="https://www.harborbikes.example/prices.html">
</head>
<body>
<h1>Prices</h1>
<p>City bike: 40 per day. Mountain bike: 70 per day.</p>
<a href="/">Home</a>
</body>
</html>
FIXTURE
cat > robots.txt <<'FIXTURE'
User-agent: *
Allow: /

Sitemap: https://www.harborbikes.example/sitemap.xml
FIXTURE
cat > sitemap.xml <<'FIXTURE'
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://www.harborbikes.example/</loc></url>
<url><loc>https://www.harborbikes.example/prices.html</loc></url>
</urlset>
FIXTURE
