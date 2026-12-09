 <p align="center">
  <img src="src/rogers-banner.png" alt="ROGERS — AI Student Project Orchestrator" width="100%">
</p>

<h1 align="center">ROGERS — AI Student Project Orchestrator</h1>

<p align="center">
  <strong>IDEA → RESEARCH → BUILD → TEST → SHIP</strong>
</p>

<p align="center">
  An intelligent AI-powered platform that transforms a student's project idea into a complete, tested, and organized software project.
</p>

---

# 🛡️ ROGERS
 
**IDEA → PLAN → BUILD → TEST → DEPLOY**
A local-first AI project orchestration platform for turning a software idea into a structured, tested project.
 
[![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)](#)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](#)
[![React](https://img.shields.io/badge/React-61DAFB?style=for-the-badge&logo=react&logoColor=black)](#)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](#)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)](#)
 
> **ROGERS** is a local-first AI project orchestration platform.
>
> It takes a one-line project idea through research, requirements, architecture, technology selection, and a development roadmap, then continues into scaffolding, implementation, testing, repair, Git operations, delivery packaging, and deployment planning — with human approval at the blueprint stage.
 
The name and interface are inspired by Captain America (Steve Rogers). The UI follows a strategic command-center theme with balanced blue, red, and white colors.
 
## 🌟 Vision
 
Software development is split across many tools: research, planning, coding, testing, version control, and deployment. ROGERS brings these steps into one workspace so a developer can describe an idea and move through the full lifecycle while staying in control of the important decisions.
 
## 🎯 Purpose
 
- Turn a one-line idea into a reviewed, structured project blueprint
- Keep the developer in control through review, modify, regenerate, and approve steps
- Generate and verify a runnable project with bounded automated repair
- Package, version, and plan deployment of the finished project
- Run locally by default, with the AI provider chosen by the user
 
## 🏗 Architecture
 
> The diagram groups modules by the backend folder layout. Check the connections against the code before treating it as exact call flow.
 
```mermaid
graph TD
    UI["Frontend: React + TypeScript + Vite"] --> API["frontend/src/api client"]
    API --> MAIN["FastAPI app (backend/app/main.py)"]
    MAIN --> ROUTES["routes/"]
    MAIN --> SEC["security/ (Google auth, session, credential vault)"]
    ROUTES --> ORCH["orchestrator.py (blueprint stages)"]
    ROUTES --> SCAF["scaffolder.py"]
    ROUTES --> IMPL["implementation/"]
    ROUTES --> MISSION["mission/"]
    ROUTES --> AGENTS["agents/ (multi-agent execution)"]
    ROUTES --> GIT["git/"]
    ROUTES --> DELIV["delivery/"]
    ROUTES --> DEPLOY["deployment/"]
    ORCH --> PROV["providers/ (Builtin Expert, Groq, OpenAI, Ollama)"]
    IMPL --> PROV
    AGENTS --> PROV
    ORCH --> STORE["storage.py (JSON files in data/)"]
    SCAF --> OUT["generated_projects/"]
    DELIV --> PKG["dist_packages/"]
```
 
**Design principle:** AI access sits behind a provider abstraction, so the platform does not depend on one fixed model. The built-in provider is the default and needs no external model download.
 
## 🔄 Workflow
 
```mermaid
flowchart TD
    A["One-line project idea"] --> B["Research and domain analysis"]
    B --> C["Requirements engineering"]
    C --> D["System architecture"]
    D --> E["Technology stack selection"]
    E --> F["Development roadmap"]
    F --> G["Human review and approval"]
    G --> H["Project scaffolding"]
    H --> I["Task planning and execution"]
    I --> J["Code generation"]
    J --> K["Testing and debugging"]
    K --> L{"Tests passed?"}
    L -- "No" --> M["Bounded repair attempts"]
    M --> K
    L -- "Yes" --> N["Git and delivery packaging"]
    N --> O["Deployment planning"]
    O --> P["Finished project"]
```
 
At the blueprint stages (research through roadmap), the user can review, modify, regenerate with guidance, and approve each stage before ROGERS proceeds.
 
## 📁 Current Repository
 
```
ROGERS/
├── backend/
│   ├── app/
│   │   ├── routes/            # API routers
│   │   ├── providers/         # AI provider abstraction
│   │   ├── security/          # auth, session, credential vault
│   │   ├── implementation/    # task-based implementation
│   │   ├── mission/
│   │   ├── agents/            # multi-agent execution
│   │   ├── git/               # status, diff, commit, push
│   │   ├── delivery/          # packaging, verification reports
│   │   ├── deployment/        # detection, planning, execution, rollback
│   │   ├── main.py
│   │   ├── models.py          # Pydantic models
│   │   ├── storage.py         # JSON-based persistence
│   │   ├── orchestrator.py
│   │   └── scaffolder.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── App.tsx
│   │   └── types.ts
│   └── package.json
├── src/                       # banner image
├── tests/
├── data/                      # stored project data
├── generated_projects/        # generated project output
├── dist_packages/             # delivery packages
├── .env.example
├── .gitignore
└── README.md
```
 
*Storage is JSON-based. ROGERS does not use a SQL database.*
 
## ✅ Current Features
 
- Project research and planning with AI assistance
- Five-stage blueprint: research, requirements, architecture, technology stack, development roadmap
- Human approval workflow: review, modify, regenerate with guidance, approve
- Project scaffolding
- Task-based implementation orchestration
- Multi-agent parallel execution
- Code validation and automated testing
- Bounded error-repair workflow
- Project snapshots and rollback protections
- Git status, diff, commit, and push operations
- Delivery packaging and verification reports
- Deployment detection and planning
- Deployment execution and rollback workflows
- Google authentication (OpenID Connect)
- Encrypted per-user API-key vault
- Privacy controls, data export, and account management
- Strategic command-center interface
 
## 🤖 AI Providers
 
| Provider | Type | Notes |
| -------- | ---- | ----- |
| Builtin Expert | Built in | Default. No external model download or API key needed |
| Ollama | Local | Runs local models. Hardware needs depend on the model you pick |
| Groq | External | Requires `GROQ_API_KEY` |
| OpenAI | External | Requires `OPENAI_API_KEY` |
 
The backend provider is selected with `ROGERS_AI_PROVIDER`.
 
## 🔐 Security and Privacy
 
- Sign-in uses Google OpenID Connect. Set `ROGERS_GOOGLE_CLIENT_ID` (backend) and `VITE_GOOGLE_CLIENT_ID` (frontend).
- Authentication for project routes is controlled by `ROGERS_REQUIRE_AUTH`. Session lifetime is set by `ROGERS_SESSION_TTL_HOURS`.
- Each user has an encrypted API-key vault, using AES-256-GCM. Windows DPAPI is also part of the encryption design. `ROGERS_MASTER_KEY` is an optional master encryption key.
- Privacy controls include data export and account management.
- Never commit `.env` files, API keys, or encryption secrets.
 
**Important caveats**
 
- Keys saved in the vault do not yet automatically drive AI generation. Live provider selection through saved credentials is still planned.
- A credential format check is not a live provider connectivity test. A key that passes format validation can still fail against the real provider.
 
## 🧪 Testing
 
Run the backend tests from the repository root:
 
```bash
pytest tests/ -v
```
 
Build the frontend:
 
```bash
cd frontend
npm run build
```
 
Last recorded results (development session of December 9, 2026, commit `b5551f9`): 72 backend tests passed and the frontend production build succeeded. These are recorded results, not a fresh run. Re-run both commands to confirm on your machine.
 
## 🚧 In Progress / Planned
 
- Fully integrated live AI-provider selection through saved API credentials
- End-to-end validation of external providers with real personal API keys (pending)
- Real-world deployment verification. Docker, Render, Vercel, Netlify, and Railway are supported targets, but not every platform has been tested
- Further improvement of autonomous engineering and multi-agent coordination
 
**Known gaps**
 
- No GitHub Release has been published
- ROGERS is under active development and has no evidence of production readiness
- Screenshots and a demo are not yet included
 
## ▶ Run
 
### Requirements
 
- Windows 10/11 or another supported Python environment
- Python compatible with `backend/requirements.txt`
- Node.js and npm
- Git
- A Google OAuth client ID, for Google sign-in
- Optional: external AI API keys, or a running Ollama instance
 
### Backend
 
```bash
git clone https://github.com/ajeem-suban/ROGERS.git
cd ROGERS
python -m venv backend\.venv
backend\.venv\Scripts\activate
pip install -r backend\requirements.txt
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
 
The activation path above is for Windows. On Linux or macOS, use `source backend/.venv/bin/activate`.
 
### Frontend (development mode)
 
In a second terminal:
 
```bash
cd frontend
npm install
npm run dev
```
 
Open `http://localhost:5173`. The production-served app is available at `http://127.0.0.1:8000`.
 
### Environment variables
 
Copy `.env.example` to `.env` and fill in what you need.
 
| Variable | Purpose |
| -------- | ------- |
| `HOST` | Backend host |
| `PORT` | Backend port |
| `RELOAD` | Development reload option |
| `ROGERS_COOKIE_SECURE` | Secure cookie setting for HTTPS |
| `ROGERS_SESSION_TTL_HOURS` | Session lifetime |
| `ROGERS_REQUIRE_AUTH` | Require authentication for project routes |
| `ROGERS_MASTER_KEY` | Optional master encryption key |
| `ROGERS_GOOGLE_CLIENT_ID` | Google OAuth client ID (backend) |
| `VITE_GOOGLE_CLIENT_ID` | Google OAuth client ID (frontend) |
| `ROGERS_AI_PROVIDER` | Backend AI provider selection |
| `OPENAI_API_KEY` | Optional OpenAI API key |
| `GROQ_API_KEY` | Optional Groq API key |
 
## 🤝 Contributing
 
Fork → Branch → Commit → Pull Request
 
## 📜 License
 
No license file has been verified in this repository yet. Add a `LICENSE` file before declaring a license.
 
*ROGERS is being built to take a developer from a first idea to a delivered project, with the developer in command at every important decision.*
 