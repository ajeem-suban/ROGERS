# ROGERS — Google Authentication Setup Guide

ROGERS uses **free Google Identity Services (OpenID Connect)** with backend ID-token verification (`google-auth`). No paid authentication service is required.

## 1. Create Google OAuth 2.0 Client ID
1. Open [Google Cloud Console](https://console.cloud.google.com/) -> **APIs & Services** -> **Credentials**.
2. Configure the **OAuth consent screen** (External or Internal) with `openid`, `email`, and `profile` scopes.
3. Click **Create Credentials** -> **OAuth client ID** -> **Web application**.
4. Under **Authorized JavaScript origins**, add:
   - Local testing: `http://localhost:5173`, `http://127.0.0.1:8000`
   - Production: `https://your-domain.example.com`
5. Copy the **Client ID** (e.g., `1234567890-abc.apps.googleusercontent.com`). **No Client Secret is needed** for the ID-token flow.

## 2. Configure ROGERS
- Backend: set `ROGERS_GOOGLE_CLIENT_ID=<your-client-id>`
- Frontend: set `VITE_GOOGLE_CLIENT_ID=<your-client-id>` and run `npm run build` in `frontend/`.

## 3. Live Verification Steps (Post-Phase 9)
1. Start ROGERS and click **Sign in with Google** in the header.
2. Complete Google sign-in in the popup.
3. Confirm `POST /api/auth/google` returns `200`, sets `HttpOnly` `rogers_session` cookie, and switches the header button to your display name (**Account & Vault**).
4. Test **Sign Out** and **Revoke All Active Sessions**.
