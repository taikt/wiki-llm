
Enough information. Here is the full analysis:

---

## 1. Can I build an iPhone app?

**Yes**, but there is one core constraint:

> **iOS does not allow running a background server process** → a Python FastAPI server **cannot run on iPhone** the way Electron runs on Mac.

This means the iPhone can only be a **client** connecting to a server running elsewhere (a Mac at home, a VPS, the cloud).

---

## 2. Options (3 approaches)

### Approach A — PWA (Progressive Web App) ✅ Recommended
Deploy the Python server to the cloud → access from the iPhone via Safari → "Add to Home Screen" → looks like a native app.

```
iPhone Safari → https://your-wiki.com → Python server (cloud)
```

**Pros**: No new code to write (reuse the web UI just built as-is), **no App Store needed**, **completely free**, the Copilot token stays on the server.

### Approach B — Capacitor (the mobile equivalent of Electron)
Wrap the React web app → native iOS app using `WKWebView`, exactly like Electron's mechanism.

```bash
cd ai_projects/wiki/web
npm install @capacitor/core @capacitor/cli @capacitor/ios
npx cap init "Wiki" "com.yourname.wiki"
npx cap add ios
npm run build       # build React
npx cap sync        # copy the build into the iOS project
npx cap open ios    # open Xcode → build .ipa
```

The app still connects to a **remote server**; it does not run Python locally.

**Cons**: Needs Xcode, needs a Mac to build, needs $99/year to publish on the App Store.

### Approach C — React Native
Rewrite the UI in React Native. Most complex, most native. Not suitable because the current codebase is React web.

---

## 3. Publishing to the App Store — costs

| Item | Cost |
|---|---|
| Apple Developer Program | **$99/year** (required) |
| TestFlight (internal beta) | Included in $99/year |
| Upload the app to the store | Free (after you have an account) |
| Apple's commission | 30% on in-app purchases (the wiki is free → no impact) |
| Google Play (Android) | **$25 one-time** |

> **If used internally only** (no public publishing): use TestFlight or Enterprise distribution, or **just use a PWA** → costs nothing.

---

## 4. Copilot token on iPhone

**Nothing to do on the iPhone.** The token is managed entirely server-side:

```
iPhone app/browser
    │  HTTP request
    ▼
Python FastAPI server (Mac/VPS)
    │  uses the GitHub OAuth token from ~/.config/llm-wiki/copilot/
    ▼
GitHub Copilot API → returns results to the iPhone
```

Copilot uses the **Device Code OAuth flow** — when setting up the server for the first time, you open a terminal on the Mac, visit `github.com/login/device`, enter the code once → the token is cached. The iPhone never needs to touch that token.

---

## Practical Recommendation

Given the wiki's current mechanism, **the simplest approach**:

1. Deploy the Python wiki server to **Railway / Render / VPS** (the free tier is enough)
2. Set the `COPILOT_GITHUB_TOKEN_TAIKT` env var on the server
3. Access via Safari on iPhone → Add to Home Screen → **free PWA**, no App Store, no Xcode, no extra code to write