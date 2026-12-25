# Deploying to OVHcloud

The app is a Python server with a SQLite file. It needs a machine that keeps running and keeps its disk: an OVHcloud **VPS** or a
**Public Cloud instance** with Ubuntu 24.04 or Debian 12. The smallest size is enough to start.

1. Point the domain at the server: an `A` record with its IP address. Open ports 80 and 443.
2. On the server:

```sh
git clone https://github.com/abusamet/true-north-central-hr.git && cd true-north-central-hr
sudo ./deploy/install.sh hr.example.com you@example.com
```

The script sets up the service, HTTPS (Caddy gets the certificate) and a daily backup kept for 14 days in `/var/lib/tnhr/backups`.
It starts **without sample data or demo passwords** (`TNHR_DEMO=0`) and prints a one-time administrator password.

- **Update:** `git pull`, then the same command. It makes a backup first.
- **Go back:** `git checkout <old tag>`, then the same command.
- **Settings:** `/etc/tnhr.env` (email, Google sign-in; names are in `.env.example`), then `sudo systemctl restart tnhr`.
- **Logs:** `journalctl -u tnhr`.
- Copy the backups to another place as well. A backup on the same disk does not survive the loss of the server.

**Checked so far:** the script's syntax and the app's empty first start. It has not yet run on an OVHcloud server.
