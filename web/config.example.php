<?php
// Copy to ~/jds-config.php on the host (your home folder, NOT public_html),
// fill in the database from cPanel > MySQL Databases, and never commit the copy.
return [
    'db_host' => 'localhost',
    'db_name' => 'CPANELUSER_jds',
    'db_user' => 'CPANELUSER_jds',
    'db_pass' => 'the password from cPanel',
    'data_dir' => __DIR__ . '/jds-data',   // synced files, next to this file, outside public_html
];
