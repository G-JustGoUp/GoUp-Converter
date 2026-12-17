<?php
// Replaces the hosting's "site under construction" placeholder that was in public_html.
// The site's home page is index.html.
header('Location: /', true, 301);
