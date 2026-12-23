# Security
Demo credentials are sandbox-only; change them before any real deployment. Report vulnerabilities privately to the maintainer. Never commit real candidate/employee data.
Known limits: sign-in tokens are kept in the browser's local storage and sent in a header, so cross-site form attacks do not apply, but a script running in the page could read them; the content policy allows only the app's own scripts. The app does not provide HTTPS itself; use a reverse proxy. The database file and backups are not encrypted; protect them on the server.
