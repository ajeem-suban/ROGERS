# ROGERS — Environment Configuration Reference

| Variable | Required in Prod | Default | Purpose |
|----------|------------------|---------|---------|
| `ROGERS_ENV` | **Yes** (`production`) | `development` | Enables strict production auth, HTTPS cookie, and CORS checks |
| `ROGERS_REQUIRE_AUTH` | **Yes** (`true`) | `false` | Rejects unauthenticated `/api/projects` requests with `401` |
| `ROGERS_COOKIE_SECURE` | **Yes** (`true`) | `false` | Marks `rogers_session` and `rogers_csrf` cookies `Secure` |
| `ROGERS_GOOGLE_CLIENT_ID` | **Yes** | `""` | Google OAuth 2.0 Client ID for backend ID-token `aud` verification |
| `VITE_GOOGLE_CLIENT_ID` | **Yes** (at build) | `""` | Google OAuth 2.0 Client ID embedded in frontend bundle |
| `ROGERS_CORS_ORIGINS` | **Yes** (if split-origin) | `""` | Comma-separated `https://` origins (no `localhost`, `127.0.0.1`, or `*`) |
| `ROGERS_MASTER_KEY` | Recommended (non-Windows) | DPAPI | 32-byte base64 AES-256-GCM Master Key (KEK) |
| `ROGERS_TRUSTED_PROXIES` | If behind proxy | `""` | Comma-separated trusted reverse-proxy IPs for `X-Forwarded-For` |
| `ROGERS_SESSION_TTL_HOURS` | Optional | `24` | Session lifetime in hours |
| `ROGERS_AI_PROVIDER` | Optional | `builtin-expert` | AI provider (`builtin-expert`, `openai`, `groq`, `ollama`) |
