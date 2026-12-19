# JustDoStuff.eu

The website and, from JustDashboards 0.3.6, the opt-in sync API. Runs on shared hosting with PHP 8 and
MariaDB (cPanel). Design: [JustDashboards web sync on JustDoStuff.eu](https://claude.ai/artifact/3yBMVhHbNYsm9LK84mQ2qF).

| Path | What |
|---|---|
| `public/` | Copied into `public_html` on deploy: the landing page, `.htaccess`, `api/` |
| `public/api/health.php` | Setup check: PHP, config, database, data folder |
| `public/api/index.php` | The Sync2Stuff API (calls listed at the top of the file) |
| `public/api/cron.php` | Daily cleanup: deletes data 12 months after its last sync |
| `public/privacy.html` | The privacy policy the app links to |
| `public/index.html`, `public/<app>/`, `public/contact/` | Homepage (Latest news + app cards), one features page per app, and Get in touch (one form: question, idea or region request, sent to `POST /api/form`). All written by `make_pages.py` |
| `news/` | Latest news on the homepage: one `YYYY-MM-DD-name.md` per item, newest 3 shown (see `news/README.md`) |
| `public/site.css`, `public/site.js`, `public/fonts/` | Shared look, light/dark switch, news carousel; fonts served from here (no Google Fonts) |
| `public/idea/`, `public/justgoup/request-region/` | Old form addresses: `.htaccess` redirects them to `/contact/?topic=idea` / `?topic=region` |
| `public/d/index.html`, `public/d/app.html` | Web dashboards: sign-in page, and the dashboards themselves (`?demo` for made-up sessions). Its own page, separate from the app's `goupconverter/dashboard.html` |
| `public/download.js` | Picks the JustDashboards download for the visitor's computer (homepage and its page) |
| `schema.sql` | The database tables, run once |
| `public/api/migrations/` | Database updates, applied automatically in name order (never served) |
| `public/api/migrate.php` | Applies the database updates not yet run; CLI only |
| `public/d/` | The personal page: `JustDoStuff.eu/d/#<one-time code>` from JustDashboards |
| `config.example.php` | Template for `~/jds-config.php` (database password; never in git) |
| `../.cpanel.yml` | What cPanel runs on deploy |

On the host, only `public_html` is replaced by a deploy. `~/jds-config.php` and `~/jds-data/` (the synced
files) sit outside it and are never served directly.

## First setup (once)

1. **cPanel › Git Version Control › Create.** Clone URL `https://github.com/G-JustGoUp/JustDashboards.git`,
   repository path `repositories/GoUp-Converter`, name `JustDashboards`.
2. **cPanel › phpMyAdmin**, select the database, **SQL** tab: paste `schema.sql` and run it.
3. **cPanel › File Manager**, in your home folder (the one that holds `public_html`, not inside it):
   1. create a folder `jds-data`;
   2. create a file `jds-config.php`, paste `config.example.php` into it and fill in the database name, user and
      password from **MySQL Databases**. Set its permissions to 600.
4. Deploy (below), then open <https://justdostuff.eu/api/health.php>. Every line should say `true` and the
   last one `"ready": true`.
5. Test that JSON uploads get past the host's filter:
   `curl -X POST -d '{"test":[1,2,3]}' https://justdostuff.eu/api/health.php` should answer `"valid_json": true`.
   A 403 or 406 means ModSecurity blocked it: ask the host to allow POST to `/api/`.

## Daily cleanup (once)

**cPanel › Cron Jobs:** add a job **Once Per Day** with the command
`php /home/justdost/public_html/api/cron.php`. It deletes users who haven't synced for 12 months.

## Database changes

Automatic. After every deploy, `.cpanel.yml` runs `api/migrate.php`, which applies each new file in
`public/api/migrations/` once, in name order, with the login in `~/jds-config.php`, and records it in the
`schema_migrations` table. `cron.php` runs the same check as a safety net. Write each new file so it is safe to
run twice (`IF EXISTS` / `IF NOT EXISTS`): MariaDB can't roll back table changes, so a failed file is retried
from the top. `/api/health.php` lists `db_updates_pending`, shows `db_update_failed` with the error, and says
`"ready": true` only when none are pending.

## Deploy a new version

**cPanel › Git Version Control › Manage › Pull or Deploy:** **Update from Remote**, then **Deploy HEAD Commit**.

Or automatically: **cPanel › Cron Jobs**, every 15 minutes (`*/15 * * * *`), with this command (one line). It pulls
`main` and deploys it, so whatever is merged on GitHub is live within 15 minutes:

    uapi VersionControl update repository_root=/home/justdost/repositories/GoUp-Converter branch=main >/dev/null && uapi VersionControlDeployment create repository_root=/home/justdost/repositories/GoUp-Converter >/dev/null

## Gym lists for the JustGoUp watch app

`https://justdostuff.eu/justgoup/data/<file>.json` serves the gym lists (`regions.json`, one file per region,
`app-version.json`). They are edited only in the JustGoUp repository; its own `.cpanel.yml` copies them into
`public_html/justgoup/data/`. This repository only adds that folder's `.htaccess` (JSON type, 1-hour cache).

One-time setup: **cPanel › Git Version Control › Create**, clone URL `https://github.com/G-JustGoUp/JustGoUp.git`,
repository path `repositories/JustGoUp`. Then add a second line to the cron job above (or append it to the same
command with `;`):

    uapi VersionControl update repository_root=/home/justdost/repositories/JustGoUp branch=main >/dev/null && uapi VersionControlDeployment create repository_root=/home/justdost/repositories/JustGoUp >/dev/null

## Forms: region requests, ideas, contact

`/contact/` (Get in touch) posts to `/api/form` with `kind` contact, idea or region; the old `/idea/` and `/justgoup/request-region/` redirect there with the topic picked. It goes to `jds_form` in `public/api/lib.php`.
Each one is saved in the database and emailed: region requests and contact to admin@justdostuff.eu, ideas to
ideas@justdostuff.eu (change with `notify_region`, `notify_idea`, `notify_contact` in `~/jds-config.php`).

- **Read them:** the emails, or **phpMyAdmin** › `region_requests` (one row per region; `asks` = how many asked;
  set `status` to `added` or `declined` when done, so a new ask starts a new row) and `messages` (ideas, contact).
- **Flood limits:** each form twice a day per visitor; 100 sends a day for the whole site; a hidden field and a
  3-second minimum stop simple bots (they get "ok" and nothing is stored). The visitor is a keyed hash of IP and
  day (table `request_limits`), never the IP; `cron.php` deletes it the next day, and requests and messages after
  12 months.
