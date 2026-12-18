# Deploying Career Gyan (Instaveda) on the Hostinger VPS next to Sampiksha

The app runs as its own Docker Compose project (`instaveda`): its own MySQL, API and web containers, its own
network and volumes. It publishes no ports. Sampiksha's Caddy (which owns ports 80/443 and the HTTPS certificates)
reaches it over Docker as `instaveda-web`, so you only add one small site block to the Caddyfile. Sampiksha's
containers, database and compose file are not touched.

You need: SSH access (root or a sudo user), a domain or subdomain (`uat.thetamindlabs.com`) with an
**A record pointing at the VPS IP**, about 1.5 GB of free RAM and 3 GB of free disk.

## 1. Check the server (read-only)
```
ssh root@YOUR_VPS_IP
git --version || apt-get install -y git
# copy this project to the server (step 2), then:
cd /opt/instaveda && bash deploy/preflight.sh
```
It shows free RAM and disk, Docker, which Docker networks exist and which one the Caddy container is on. If Docker is missing:
```
curl -fsSL https://get.docker.com | sh
```
Note the network name listed for the Caddy container (usually `sampiksha_default`, named after the Sampiksha project
folder); it goes into `EDGE_NETWORK` in step 3.

## 2. Put the code on the server
Either upload the project folder (without `node_modules` and `dist`) to `/opt/instaveda` with scp/SFTP:
```
scp -r instaveda root@YOUR_VPS_IP:/opt/instaveda
```
or push it to a private Git repository and `git clone` it there.

## 3. Configure
```
cd /opt/instaveda
cp .env.example .env && chmod 600 .env
openssl rand -hex 32     # paste as SECRET_KEY
openssl rand -hex 16     # paste as MYSQL_PASSWORD, and again (new value) as MYSQL_ROOT_PASSWORD
nano .env                # also set ADMIN_EMAIL, ADMIN_PASSWORD and EDGE_NETWORK (from step 1), and keys if you use them
```
Keep a copy of `SECRET_KEY`: connector tokens are encrypted with it, so changing it means re-entering them.

## 4. Start
```
bash deploy/deploy.sh
```
It checks `.env`, builds the images, starts everything, applies the database migrations and waits until the API is
healthy. The first admin user is created from `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

## 5. Connect the domain (Caddy does the HTTPS)
1. In your DNS, add an **A record** for the subdomain (`uat.thetamindlabs.com`) pointing at the VPS IP.
2. Open Sampiksha's Caddyfile (`deploy/Caddyfile` in the Sampiksha project) and add the block from
   `deploy/Caddyfile.snippet` below the existing one, with your subdomain:
```
uat.thetamindlabs.com {
	encode gzip
	reverse_proxy instaveda-web:80
}
```
   Append it with `cat >> deploy/Caddyfile` or an editor.
3. Reload Caddy from the Sampiksha project folder:
```
cd /path/to/sampiksha
docker compose -f docker-compose.prod.yml exec -w /etc/caddy caddy caddy reload --config /etc/caddy/Caddyfile
```
   If Caddy still serves only the old config (editors can replace the file Docker mounted), run
   `docker compose -f docker-compose.prod.yml restart caddy` instead; it takes a second.
4. Open `https://uat.thetamindlabs.com`. Caddy requests the certificate on the first visit. Sign in, then change the
   password from **Profile**.

## 6. Updating later
Upload the changed files (or `git pull`), then `bash deploy/deploy.sh`. Migrations run automatically and data is kept
in the Docker volumes `instaveda_dbdata` and `instaveda_uploads`.

## 7. Backups (recommended)
```
bash deploy/backup.sh                # test once: writes db-*.sql.gz and uploads-*.tar.gz to ~/instaveda-backups
crontab -e                           # then add the line:
30 2 * * * cd /opt/instaveda && bash deploy/backup.sh >> /var/log/instaveda-backup.log 2>&1
```
Backups older than 14 days are deleted. Restore the database with
`gunzip -c db-DATE.sql.gz | docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"'`.

## Useful commands
```
docker compose ps                    # status
docker compose logs -f backend       # API log (errors, collections)
docker compose restart backend
docker compose down                  # stop (data is kept); never add -v unless you want to wipe the database
```

## Notes
- Memory is capped (MySQL 768 MB, API 1 GB, web 128 MB; see `.env`), so the app cannot starve Sampiksha.
- Uploads up to 60 MB work (Caddy has no body limit; the web container allows 64 MB); long processing runs get a 5 minute timeout.
- The API runs one worker on purpose (the scheduler and processing status live in-process).
- If the VPS has less than 2 GB of free RAM, add swap first: `fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile`.
- Sample data in `backend/sample_data` is not loaded automatically. Upload your own files from **Upload & Ingest**.
