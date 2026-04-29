# NEXUS Site Builder — Elite Feature Build Prompt
## For Claude Code (Claude Terminal) or Claude Max

---

## ROLE & CONTEXT

You are Bill Asmar's Chief Technology Officer, PhD-level Software Architect, and Lead Engineer. You are building a new elite-grade module called **NEXUS Site Builder** inside **PromptVault** — an AI-powered SaaS platform (Next.js 16 / TypeScript / Neon PostgreSQL / Clerk Auth / Tailwind CSS v3 / Vercel).

PromptVault's existing repo is at:
`C:\Users\Bill Asmar\OneDrive - ONeill Contractors, Inc\PROMPT VAULT\promptvault`

Stack: Next.js 16.2, TypeScript, Tailwind CSS v3, Neon (PostgreSQL via @neondatabase/serverless Pool), Clerk (@clerk/nextjs v7), Anthropic SDK, Vercel deployment.

You must integrate seamlessly into this existing codebase — matching all existing design tokens, component patterns, and architecture conventions exactly.

---

## MODULE OVERVIEW: NEXUS Site Builder

NEXUS Site Builder is a no-code website generation engine. A user provides one of two inputs:

**Option A — Repository Import**
User pastes a GitHub repo URL → system clones it, analyzes the stack with Claude, auto-provisions all required third-party services (Neon, Clerk, Vercel), and deploys it to production. User receives a live URL within minutes.

**Option B — Website Reverse-Engineer**
User pastes any live website URL → Claude analyzes its design system, layout structure, color palette, typography, and component patterns → generates a clean, original Next.js + Tailwind CSS recreation inspired by the design → deploys it.

Both paths share the same deployment pipeline and dashboard.

---

## PHASE 1 — DATABASE SCHEMA

Add these tables to the existing Neon PostgreSQL database. Write a migration file at `neon/migrations/002_site_builder.sql`:

```sql
-- Projects table — one row per site build
CREATE TABLE IF NOT EXISTS site_projects (
  id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
  user_id TEXT REFERENCES profiles(id) ON DELETE CASCADE NOT NULL,
  name TEXT NOT NULL,
  description TEXT,
  input_type TEXT NOT NULL CHECK (input_type IN ('repository', 'website')),
  input_url TEXT NOT NULL,
  detected_stack JSONB DEFAULT '{}',        -- { framework, language, styling, auth, db, packages[] }
  required_services JSONB DEFAULT '[]',     -- [{ service, reason, status }]
  provisioned_services JSONB DEFAULT '{}',  -- { neon: {...}, clerk: {...}, vercel: {...} }
  env_vars JSONB DEFAULT '{}',              -- encrypted key-value store
  build_status TEXT DEFAULT 'pending' CHECK (build_status IN (
    'pending', 'analyzing', 'provisioning', 'building', 'deploying', 'live', 'failed', 'cancelled'
  )),
  build_log TEXT[],
  live_url TEXT,
  vercel_project_id TEXT,
  vercel_deployment_id TEXT,
  error_message TEXT,
  ai_analysis TEXT,                         -- Claude's full analysis report
  generated_code_url TEXT,                  -- GitHub repo of generated code (Option B)
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Build steps — granular progress tracking
CREATE TABLE IF NOT EXISTS site_build_steps (
  id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
  project_id UUID REFERENCES site_projects(id) ON DELETE CASCADE NOT NULL,
  step_number INTEGER NOT NULL,
  step_name TEXT NOT NULL,
  step_status TEXT DEFAULT 'pending' CHECK (step_status IN ('pending', 'running', 'complete', 'failed', 'skipped')),
  step_output TEXT,
  duration_ms INTEGER,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  completed_at TIMESTAMPTZ
);

-- Service templates — pre-configured provisioning recipes
CREATE TABLE IF NOT EXISTS service_templates (
  id UUID DEFAULT uuid_generate_v4() PRIMARY KEY,
  name TEXT NOT NULL,
  service_type TEXT NOT NULL CHECK (service_type IN ('database', 'auth', 'hosting', 'storage', 'email', 'payments')),
  provider TEXT NOT NULL,
  config_schema JSONB NOT NULL,
  setup_instructions TEXT,
  api_endpoint TEXT,
  is_active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Triggers
CREATE TRIGGER site_projects_updated_at
  BEFORE UPDATE ON site_projects
  FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE INDEX IF NOT EXISTS site_projects_user_idx ON site_projects(user_id);
CREATE INDEX IF NOT EXISTS site_projects_status_idx ON site_projects(build_status);
CREATE INDEX IF NOT EXISTS site_build_steps_project_idx ON site_build_steps(project_id);
```

---

## PHASE 2 — API ROUTES

Create these API routes under `src/app/api/builder/`:

### `POST /api/builder/analyze`
**Purpose:** Analyze a repo or website URL with Claude and return detected stack + required services

```typescript
// Input: { inputType: 'repository' | 'website', url: string }
// Output: { 
//   detectedStack: StackAnalysis,
//   requiredServices: ServiceRequirement[],
//   aiAnalysis: string,
//   estimatedBuildTime: string,
//   complexity: 'simple' | 'moderate' | 'complex'
// }
```

- For repositories: fetch `package.json`, `README.md`, config files via GitHub API (no auth needed for public repos)
- For websites: use `cheerio` to parse HTML structure, extract CSS variables, font families, color patterns, component patterns
- Send all gathered context to Claude Sonnet with a specialized prompt that identifies: framework, auth system, database needs, styling system, required env vars, deployment requirements
- Return structured JSON analysis

### `POST /api/builder/create`
**Purpose:** Create a new site project and begin the build pipeline

```typescript
// Input: { inputType, url, name, description, selectedServices: string[] }
// Output: { projectId: string, buildSteps: BuildStep[] }
```

- Create row in `site_projects`
- Create all build step rows in `site_build_steps`
- Return project ID immediately (build runs async via streaming)
- Trigger the build pipeline

### `GET /api/builder/status/[projectId]`
**Purpose:** Server-Sent Events stream of real-time build progress

```typescript
// Returns: SSE stream with events:
// { type: 'step_update', stepId, status, output }
// { type: 'log', message }
// { type: 'complete', liveUrl }
// { type: 'error', message }
```

- Use `ReadableStream` with SSE format
- Poll `site_build_steps` every 2 seconds and stream updates
- Close stream when build reaches `live` or `failed` status

### `GET /api/builder/projects`
**Purpose:** List all projects for the current user

### `DELETE /api/builder/projects/[projectId]`
**Purpose:** Cancel or delete a project

### `POST /api/builder/provision`
**Purpose:** Provision a specific third-party service for a project

```typescript
// Input: { projectId, service: 'neon' | 'clerk' | 'vercel' | 'supabase', config: {} }
// Output: { success: boolean, credentials: {}, instructions: string }
```

---

## PHASE 3 — BUILD PIPELINE ENGINE

Create `src/lib/builder/` with these modules:

### `src/lib/builder/analyzer.ts`
```typescript
// GitHub repo analyzer
export async function analyzeRepository(url: string): Promise<StackAnalysis>
// Fetches: package.json, next.config.*, .env.example, README.md, tsconfig.json
// Parses dependencies to detect: framework, auth lib, DB lib, styling, state mgmt
// Returns structured StackAnalysis object

// Website analyzer  
export async function analyzeWebsite(url: string): Promise<WebsiteAnalysis>
// Fetches HTML via fetch() with proper headers
// Extracts: CSS variables, font families, color palette, layout structure
// Identifies component patterns: nav, hero, cards, footer, forms
// Returns structured WebsiteAnalysis object
```

### `src/lib/builder/claude-analyzer.ts`
```typescript
// Uses Claude Sonnet to produce deep analysis
export async function claudeAnalyzeStack(rawData: RawAnalysisData): Promise<ClaudeAnalysis>
// System prompt:
// "You are a senior DevOps and full-stack architect. Analyze this project data and return
//  a JSON object identifying: detected_framework, detected_auth, detected_database,
//  detected_styling, required_env_vars (array of {key, description, required}),
//  required_services (array of {service, provider, reason, priority}),
//  deployment_requirements, estimated_complexity (simple|moderate|complex),
//  setup_steps (ordered array of what needs to happen before deployment),
//  potential_issues (array of things that might cause problems)"
```

### `src/lib/builder/provisioner.ts`
```typescript
// Neon provisioner — creates a new Neon project via Neon API
export async function provisionNeon(projectName: string): Promise<NeonCredentials>
// Returns: { connectionString, projectId, dashboardUrl }

// Vercel provisioner — creates and deploys via Vercel API
export async function provisionVercel(repoUrl: string, envVars: Record<string, string>): Promise<VercelDeployment>
// Returns: { deploymentUrl, projectId, deploymentId }

// Clerk provisioner — instructions + manual setup guide (no auto-provisioning API available)
export async function getClerkSetupInstructions(stack: StackAnalysis): Promise<string>
// Returns: step-by-step human-readable instructions

// Generic env var generator
export async function generateEnvVars(stack: StackAnalysis, provisioned: ProvisionedServices): Promise<Record<string, string>>
// Returns: complete .env object ready for injection
```

### `src/lib/builder/code-generator.ts`
```typescript
// For Option B (website reverse-engineering)
export async function generateFromWebsite(analysis: WebsiteAnalysis): Promise<GeneratedProject>
// Uses Claude to generate:
// 1. Complete Next.js page structure
// 2. Tailwind CSS design tokens matching detected colors/fonts
// 3. Component files for each detected UI section
// 4. Layout and navigation
// 5. package.json with correct deps
// Returns: { files: {[path]: content}, structure: string }

// Write generated code to a temp GitHub repo via GitHub API
export async function publishGeneratedCode(project: GeneratedProject, projectName: string): Promise<string>
// Returns: GitHub repo URL
```

### `src/lib/builder/pipeline.ts`
```typescript
// Master orchestrator — runs the full build pipeline
export async function runBuildPipeline(projectId: string, userId: string): Promise<void>

// Pipeline steps:
const PIPELINE_STEPS = [
  { id: 1, name: 'Fetching project data',         handler: fetchProjectData },
  { id: 2, name: 'AI stack analysis',              handler: runAiAnalysis },
  { id: 3, name: 'Provisioning database',          handler: provisionDatabase },
  { id: 4, name: 'Provisioning authentication',    handler: provisionAuth },
  { id: 5, name: 'Generating environment config',  handler: generateEnvConfig },
  { id: 6, name: 'Deploying to Vercel',            handler: deployToVercel },
  { id: 7, name: 'Running health check',           handler: runHealthCheck },
  { id: 8, name: 'Finalizing & going live',        handler: finalize },
]

// Each step:
// 1. Updates site_build_steps row to 'running'
// 2. Executes handler
// 3. Updates row to 'complete' or 'failed' with output
// 4. If any step fails, mark project as 'failed' with error message
// 5. On success, mark project as 'live' with live_url
```

---

## PHASE 4 — FRONTEND PAGES & COMPONENTS

### Page: `src/app/builder/page.tsx` — Builder Landing
The entry point. Full-width, elite dark design matching PromptVault's design system.

**Layout:**
```
┌─────────────────────────────────────────────────┐
│  NEXUS Site Builder                    [History] │
│  "From URL to Production in Minutes"             │
├─────────────────────────────────────────────────┤
│                                                  │
│   ┌──────────────┐    ┌──────────────────────┐  │
│   │  📦 Repository│    │  🌐 Existing Website │  │
│   │  Import       │    │  Reverse-Engineer    │  │
│   └──────────────┘    └──────────────────────┘  │
│                                                  │
│   ┌──────────────────────────────────────────┐  │
│   │ 🔗 Paste your URL here...                │  │
│   │                            [Analyze →]   │  │
│   └──────────────────────────────────────────┘  │
│                                                  │
│   Supported: GitHub, GitLab, Bitbucket          │
│   Services: Neon · Clerk · Vercel · Supabase    │
└─────────────────────────────────────────────────┘
```

### Page: `src/app/builder/analyze/[projectId]/page.tsx` — Analysis Results
Shows Claude's analysis with a clean, readable breakdown:

```
┌─────────────────────────────────────────────────┐
│  Analysis Complete ✦                             │
├──────────────┬──────────────────────────────────┤
│ Detected     │  Next.js 14 · TypeScript         │
│ Stack        │  Tailwind CSS · Supabase Auth     │
│              │  PostgreSQL · Stripe              │
├──────────────┼──────────────────────────────────┤
│ Required     │  ✅ Neon Database    [Configure]  │
│ Services     │  ✅ Clerk Auth       [Configure]  │
│              │  ✅ Vercel Deploy    [Configure]  │
│              │  ⚠️  Stripe Keys    [Manual]      │
├──────────────┼──────────────────────────────────┤
│ Complexity   │  ●●●○○  Moderate                 │
│ Est. Time    │  ~4 minutes                       │
├──────────────┴──────────────────────────────────┤
│ AI Analysis (Claude)                            │
│ "This is a Next.js 14 application using App    │
│  Router with Supabase for auth and database..." │
├─────────────────────────────────────────────────┤
│              [← Back]    [Begin Build →]        │
└─────────────────────────────────────────────────┘
```

### Page: `src/app/builder/build/[projectId]/page.tsx` — Live Build Dashboard
Real-time build progress with SSE streaming. This is the money page.

```
┌─────────────────────────────────────────────────┐
│  Building: "My Awesome App"              [Stop] │
├─────────────────────────────────────────────────┤
│                                                  │
│  ✅ Fetching project data              0.8s     │
│  ✅ AI stack analysis                  2.1s     │
│  ✅ Provisioning Neon database         3.4s     │
│  ⟳  Provisioning Clerk auth...               │
│  ○  Generating environment config              │
│  ○  Deploying to Vercel                        │
│  ○  Running health check                       │
│  ○  Finalizing & going live                    │
│                                                  │
├─────────────────────────────────────────────────┤
│  Live Log                                       │
│  > Cloning repository...                        │
│  > Detected: Next.js 14, TypeScript            │
│  > Creating Neon project: my-awesome-app       │
│  > Connection string generated ✓               │
│  > Provisioning Clerk application...           │
└─────────────────────────────────────────────────┘
```

### Page: `src/app/builder/success/[projectId]/page.tsx` — Success Screen
Elite celebration screen with the live URL and all credentials.

```
┌─────────────────────────────────────────────────┐
│              🎉 Your site is live!              │
├─────────────────────────────────────────────────┤
│                                                  │
│   https://my-app.vercel.app          [Open ↗]  │
│                                                  │
├─────────────────────────────────────────────────┤
│  Services Provisioned                           │
│  ┌────────────┬────────────┬────────────┐      │
│  │ 🟢 Neon   │ 🟢 Clerk  │ 🟢 Vercel │      │
│  │ Connected │ Active    │ Deployed  │      │
│  └────────────┴────────────┴────────────┘      │
├─────────────────────────────────────────────────┤
│  Environment Variables        [Download .env]   │
│  DATABASE_URL  ••••••••••••••        [Copy]    │
│  CLERK_KEY     ••••••••••••••        [Copy]    │
│  VERCEL_URL    https://...           [Copy]    │
├─────────────────────────────────────────────────┤
│  [View Dashboard]  [Deploy Again]  [Share]     │
└─────────────────────────────────────────────────┘
```

### Page: `src/app/builder/projects/page.tsx` — Projects History
Grid of all past builds with status badges, live URLs, and rebuild options.

### Components to build:
- `src/components/builder/UrlInput.tsx` — Smart URL input with type detection and validation
- `src/components/builder/StackBadge.tsx` — Visual badge for detected technologies
- `src/components/builder/BuildStep.tsx` — Single step with animated status indicator
- `src/components/builder/ServiceCard.tsx` — Service requirement card with config button
- `src/components/builder/LiveLog.tsx` — Scrolling terminal-style log output
- `src/components/builder/EnvVarsDisplay.tsx` — Secure env vars display with copy/download

---

## PHASE 5 — SIDEBAR INTEGRATION

Add "Site Builder" to the existing `src/components/layout/Sidebar.tsx`:

```typescript
// Add to NAV_ITEMS array:
{ href: '/builder', label: 'Site Builder', icon: '⚡', badge: 'NEW' }
```

The badge should pulse with a green dot for 30 days after launch.

---

## PHASE 6 — ENVIRONMENT VARIABLES NEEDED

Add to `.env.local` and Vercel:

```env
# Neon Management API (for provisioning new databases)
NEON_API_KEY=your_neon_api_key_here
# Get from: neon.tech → Account → API Keys

# Vercel API (for programmatic deploys)
VERCEL_API_TOKEN=your_vercel_token_here
VERCEL_TEAM_ID=your_team_id_here
# Get from: vercel.com → Settings → Tokens

# GitHub API (for reading public repos)
GITHUB_API_TOKEN=your_github_token_here
# Get from: github.com → Settings → Developer settings → Personal access tokens
# Permissions needed: public_repo (read only)
```

---

## PHASE 7 — THIRD-PARTY API INTEGRATION SPECS

### Neon Management API
```typescript
// Create a new Neon project
POST https://console.neon.tech/api/v2/projects
Authorization: Bearer ${NEON_API_KEY}
Body: {
  project: {
    name: string,
    region_id: "aws-us-east-2",
    pg_version: 16
  }
}
// Returns: { project: { id, connection_uris: [{ connection_uri }] } }
```

### Vercel Deployment API
```typescript
// Create project
POST https://api.vercel.com/v9/projects
Authorization: Bearer ${VERCEL_API_TOKEN}
Body: { name: string, framework: "nextjs" }

// Create deployment from GitHub repo
POST https://api.vercel.com/v13/deployments
Authorization: Bearer ${VERCEL_API_TOKEN}
Body: {
  name: string,
  gitSource: { type: "github", repoId: string, ref: "main" },
  projectSettings: { framework: "nextjs" },
  env: [{ key: string, value: string, target: ["production"] }]
}
// Returns: { id, url, readyState }

// Add env vars to project
POST https://api.vercel.com/v10/projects/${projectId}/env
Body: [{ key, value, target: ["production"], type: "encrypted" }]
```

### GitHub API (public repos, no auth needed for read)
```typescript
// Get file contents
GET https://api.github.com/repos/{owner}/{repo}/contents/{path}
// Returns base64 encoded content

// Parse repo URL to owner/repo
function parseGithubUrl(url: string): { owner: string, repo: string }
```

---

## PHASE 8 — CLAUDE PROMPTS (exact prompts to use)

### Stack Analysis Prompt
```
You are a senior DevOps engineer and full-stack architect with 15 years experience.

Analyze the following project data and return ONLY a valid JSON object (no markdown, no explanation):

{
  "detected_framework": "string (e.g. Next.js 14, React 18, Angular 17, Vue 3)",
  "detected_language": "string (TypeScript | JavaScript)",
  "detected_auth": "string or null (e.g. Clerk, NextAuth, Supabase Auth, Firebase Auth)",
  "detected_database": "string or null (e.g. PostgreSQL, MySQL, MongoDB, Supabase)",
  "detected_database_client": "string or null (e.g. Prisma, Drizzle, Supabase SDK, Mongoose)",
  "detected_styling": "string (e.g. Tailwind CSS, CSS Modules, Styled Components, MUI)",
  "detected_state": "string or null (e.g. Zustand, Redux, Jotai, React Query)",
  "required_env_vars": [
    { "key": "string", "description": "string", "required": true|false, "category": "database|auth|payments|storage|other" }
  ],
  "required_services": [
    { "service": "string", "provider": "string", "reason": "string", "priority": "required|optional", "auto_provisionable": true|false }
  ],
  "deployment_platform": "string (Vercel | Netlify | Railway | Render | custom)",
  "estimated_complexity": "simple|moderate|complex",
  "estimated_build_minutes": number,
  "setup_steps": ["string array of ordered setup steps"],
  "potential_issues": ["string array of things that might cause deployment problems"],
  "summary": "2-3 sentence plain English summary of what this project is and what it needs"
}

Project data:
{{PROJECT_DATA}}
```

### Website Analysis Prompt
```
You are a world-class UI/UX engineer and design systems expert.

Analyze this website's HTML/CSS and return ONLY a valid JSON object describing how to recreate it as a Next.js + Tailwind CSS application:

{
  "site_name": "string",
  "site_purpose": "string (what does this site do?)",
  "design_system": {
    "primary_color": "hex",
    "secondary_color": "hex",
    "accent_color": "hex",
    "background_color": "hex",
    "text_color": "hex",
    "font_primary": "string",
    "font_secondary": "string or null",
    "border_radius": "string (sm|md|lg|xl|2xl)",
    "spacing_scale": "string (tight|normal|loose)"
  },
  "layout_type": "string (landing|dashboard|ecommerce|blog|portfolio|saas)",
  "sections": [
    {
      "name": "string (e.g. hero, navbar, features, pricing, footer)",
      "description": "string",
      "components": ["string array of sub-components"],
      "layout": "string (full-width|contained|two-column|grid)"
    }
  ],
  "features_detected": ["string array of interactive features"],
  "suggested_components": ["string array of shadcn/ui components to use"],
  "recreation_strategy": "string (2-3 sentences on how to best recreate this)"
}

Website HTML/CSS:
{{WEBSITE_DATA}}
```

### Code Generation Prompt (Option B)
```
You are an elite Next.js and Tailwind CSS engineer. Generate a complete, production-ready Next.js 14 App Router application based on this design analysis.

Design Analysis:
{{DESIGN_ANALYSIS}}

Requirements:
- Use Next.js 14 with App Router (src/app structure)
- TypeScript throughout
- Tailwind CSS v3 for all styling
- shadcn/ui for UI components where appropriate
- Mobile-first, fully responsive
- Dark mode support
- Real content (no lorem ipsum)
- Proper semantic HTML (accessibility)
- Every component in its own file
- Clean, professional code

Return ONLY a JSON object where keys are file paths and values are the complete file contents:
{
  "src/app/page.tsx": "...",
  "src/app/layout.tsx": "...",
  "src/components/Navbar.tsx": "...",
  "tailwind.config.ts": "...",
  "package.json": "..."
}
```

---

## PHASE 9 — UI DESIGN REQUIREMENTS

The entire Site Builder module must match PromptVault's existing elite design system:

**Colors (exact values from existing globals.css):**
- Background: `#0a0a0f`
- Card: `#16162a`
- Border: `#2a2848`
- Accent purple: `#7c6aff`
- Accent teal: `#06d6a0`
- Text primary: `#f0eeff`
- Text secondary: `#9d9bc4`
- Text muted: `#5a5880`

**Animations required:**
- Build steps: pulsing animation for active step (`animate-pulse`)
- Log output: smooth auto-scroll to bottom
- Success screen: fade-in with scale animation
- Service cards: hover lift effect (`hover:-translate-y-1`)
- URL input: focus glow effect (`focus:border-[#7c6aff]`)
- Progress: smooth width transition on step completion

**Typography:**
- Headings: `font-display` (Syne)
- Body: `font-sans` (DM Sans)
- Code/logs: `font-mono` (JetBrains Mono)

**Special UI details:**
- Active build step shows animated spinning indicator
- Completed steps show green checkmark with subtle animation
- Failed steps show red X with error tooltip
- Live log has terminal aesthetic: dark bg, monospace, green text
- Service status indicators pulse green when active

---

## PHASE 10 — ERROR HANDLING & EDGE CASES

Handle all of these explicitly:

1. **Private repos** → detect 401/404 from GitHub API → show "Private repo detected. Please make it public or use a deploy token."
2. **Invalid URL** → client-side validation before API call → red border + error message inline
3. **Unsupported framework** → detected frameworks not in supported list → show "Framework not yet supported" with ETA
4. **Neon API failure** → retry once, then fall back to manual instructions with copy-pasteable connection string
5. **Vercel API rate limit** → queue the build, show "queued" status
6. **Build timeout** → after 10 minutes, mark as failed with "Build timed out" message
7. **Website scraping blocked** → detect 403/bot detection → show "Site blocks automated access. Try downloading and uploading the source."
8. **Already deployed** → detect existing Vercel project with same name → offer to redeploy or create new

---

## PHASE 11 — SUPPORTED FRAMEWORKS LIST

Auto-detect and support these:

| Framework | Detection Signal | Complexity |
|---|---|---|
| Next.js 14+ | `next` in deps | Simple |
| Next.js 13 | `next@13` in deps | Simple |
| React + Vite | `vite` + `react` in deps | Simple |
| Create React App | `react-scripts` in deps | Simple |
| Angular | `@angular/core` in deps | Moderate |
| Vue 3 + Vite | `vue` + `vite` in deps | Simple |
| Nuxt 3 | `nuxt` in deps | Moderate |
| SvelteKit | `@sveltejs/kit` in deps | Moderate |
| Remix | `@remix-run` in deps | Moderate |
| Astro | `astro` in deps | Simple |
| Express + React | `express` + `react` | Moderate |
| T3 Stack | `trpc` + `prisma` + `next` | Complex |

For unsupported frameworks: show "Coming Soon" badge with request form.

---

## PHASE 12 — EXECUTION RULES

1. **Build everything** — no stubs, no TODOs, no placeholders
2. **Match existing code style exactly** — same import order, same component patterns, same Tailwind class conventions as existing PromptVault files
3. **Every API route needs try/catch** — never let unhandled errors crash
4. **TypeScript strict mode** — all types explicit, no `any` unless absolutely necessary
5. **Build must pass** — run `npm run build` after completion and fix all errors before declaring done
6. **Real API calls** — all third-party integrations must be real working implementations, not mocked
7. **Add to sidebar** — the new route must be accessible from the main navigation
8. **Run `npm run build` at the end** — confirm zero TypeScript errors and zero build failures

---

## DELIVERABLES CHECKLIST

When complete, confirm each of these:

- [ ] `neon/migrations/002_site_builder.sql` — database migration
- [ ] `src/app/api/builder/analyze/route.ts` — analysis endpoint
- [ ] `src/app/api/builder/create/route.ts` — project creation endpoint
- [ ] `src/app/api/builder/status/[projectId]/route.ts` — SSE progress stream
- [ ] `src/app/api/builder/projects/route.ts` — list projects endpoint
- [ ] `src/lib/builder/analyzer.ts` — repo + website analysis
- [ ] `src/lib/builder/claude-analyzer.ts` — Claude AI analysis
- [ ] `src/lib/builder/provisioner.ts` — service provisioning
- [ ] `src/lib/builder/code-generator.ts` — Option B code generation
- [ ] `src/lib/builder/pipeline.ts` — master build orchestrator
- [ ] `src/app/builder/page.tsx` — landing page
- [ ] `src/app/builder/analyze/[projectId]/page.tsx` — analysis results
- [ ] `src/app/builder/build/[projectId]/page.tsx` — live build dashboard
- [ ] `src/app/builder/success/[projectId]/page.tsx` — success screen
- [ ] `src/app/builder/projects/page.tsx` — projects history
- [ ] `src/components/builder/UrlInput.tsx`
- [ ] `src/components/builder/StackBadge.tsx`
- [ ] `src/components/builder/BuildStep.tsx`
- [ ] `src/components/builder/ServiceCard.tsx`
- [ ] `src/components/builder/LiveLog.tsx`
- [ ] `src/components/builder/EnvVarsDisplay.tsx`
- [ ] Sidebar updated with Site Builder link
- [ ] `.env.local` updated with new required vars
- [ ] `npm run build` passes with zero errors

---

## START COMMAND

Begin with Phase 1 (database migration), then proceed sequentially through all phases without stopping for approval. Deliver the complete implementation in a single continuous session. When all phases are complete, run `npm run build`, fix any errors, and confirm the final build is clean.

