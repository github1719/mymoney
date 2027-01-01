# Remote Access Guide (iPhone 15 Plus via Tailscale)

MyMoney keeps all financial data strictly on your Windows laptop. **Never configure public router port forwarding.**

## Recommended Setup: Tailscale Private HTTPS

1. **Install Tailscale** on both your Windows 11 laptop and your iPhone 15 Plus (sign in to the same private Tailscale account).
2. **Keep MyMoney bound to loopback (`127.0.0.1:8000`):**
   ```bat
   scripts\start.bat
   ```
3. **Expose privately over HTTPS inside your tailnet only:**
   ```powershell
   tailscale serve --bg http://127.0.0.1:8000
   ```
   Tailscale provides a valid HTTPS certificate at `https://<your-laptop>.<tailnet>.ts.net`.
4. **Update `.env` (optional hardening):**
   ```env
   TRUST_PROXY_HEADERS=true
   COOKIE_SECURE=auto
   ALLOWED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000,https://<your-laptop>.<tailnet>.ts.net
   ```
5. **On your iPhone Safari:**
   - Open your `https://<your-laptop>.<tailnet>.ts.net` URL.
   - Sign in with your password (or Quick PIN if enabled).
   - Tap **Share → Add to Home Screen** to install MyMoney as a standalone PWA.

## Home Wi-Fi Without Tailscale
If you are only on your home Wi-Fi, run:
```bat
scripts\start.bat --lan
```
Check **Settings → Network** on your laptop for the detected `http://<LAN-IP>:8000` URL. Note: iOS Safari only enables Service Worker caching over HTTPS or `localhost`.
