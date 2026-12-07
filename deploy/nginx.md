# Publishing Puente through HTTPS (nginx)

Puente listens on 127.0.0.1. To reach it from claude.ai you need a public
HTTPS address in front of it. Example with nginx and Let's Encrypt
(replace `mcp.example.com` with your own domain):

```nginx
server {
    listen 443 ssl;
    server_name mcp.example.com;

    ssl_certificate     /etc/letsencrypt/live/mcp.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/mcp.example.com/privkey.pem;

    location /mcp {
        proxy_pass http://127.0.0.1:8090/mcp;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_buffering off;          # streamed MCP responses
        proxy_read_timeout 3600s;     # long tasks
    }

    location / { return 404; }
}
```

Get the certificate with `sudo certbot --nginx -d mcp.example.com`.

Checks before connecting Claude:

- `curl -i https://mcp.example.com/mcp` without the key must answer **401**.
- Port 8090 must not be reachable from outside (firewall).
