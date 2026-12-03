const API_BASE = (typeof window !== "undefined" && window.location && window.location.origin && window.location.origin.startsWith("http"))
      ? window.location.origin
      : "http://127.0.0.1:8000";

    async function authFetch(url, options = {}) {
      const headers = new Headers(options.headers || {});
      if (currentUser && currentUser.access_token) {
        headers.set("Authorization", `Bearer ${currentUser.access_token}`);
      }
      const res = await fetch(url, { ...options, headers });
      if (res.status === 401 && currentUser && !currentUser.is_demo && !url.includes("/auth/change-password")) {
        clearSessionState(true);
        showTopView("authView");
        showToast("Session expired. Please sign in again.", "info");
      }
      return res;
    }
    const TMDB_IMG = "https://image.tmdb.org/t/p/w500";
    const TMDB_BACKDROP = "https://image.tmdb.org/t/p/original";

    function starIcon(size = 11) {
      return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#D4AF37" style="flex-shrink:0; display:inline-block; vertical-align:middle; margin-right:3px;"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>`;
    }

    // Supported Regional & Global Industries (Clean ISO codes, zero emojis)
    const REGIONAL_INDUSTRIES = [
      { code: "ml", name: "Malayalam", native: "മലയാളം", industry: "Mollywood" },
      { code: "ta", name: "Tamil", native: "தமிழ்", industry: "Kollywood" },
      { code: "te", name: "Telugu", native: "తెలుగు", industry: "Tollywood" },
      { code: "hi", name: "Hindi", native: "हिन्दी", industry: "Bollywood" },
      { code: "kn", name: "Kannada", native: "ಕನ್ನಡ", industry: "Sandalwood" },
      { code: "en", name: "English", native: "English", industry: "Hollywood & Global" },
      { code: "ko", name: "Korean", native: "한국어", industry: "Hallyu Cinema" },
      { code: "ja", name: "Japanese", native: "日本語", industry: "Japanese Cinema" },
      { code: "es", name: "Spanish", native: "Español", industry: "Spain & LatAm" },
      { code: "fr", name: "French", native: "Français", industry: "French Cinema" },
      { code: "de", name: "German", native: "Deutsch", industry: "German Cinema" },
      { code: "it", name: "Italian", native: "Italiano", industry: "Italian Cinema" },
    ];

    const CURATED_VIBES = [
      { id: "feel_good", name: "Feel-Good & Relaxing", sub: "Warm, funny, and uplifting stories" },
      { id: "mind_bending", name: "Mind-Bending & Twists", sub: "Puzzles and shocking surprises" },
      { id: "gritty_crime", name: "Crime & Thrillers", sub: "Detective mysteries and investigations" },
      { id: "high_octane", name: "Action & Adventure", sub: "Fast-paced and exciting" },
      { id: "slow_burn", name: "Deep & Emotional Drama", sub: "Great acting and powerful stories" },
      { id: "dark_mystery", name: "Dark & Scary", sub: "High suspense, mystery, and thrills" },
    ];

    let authMode = "login";
    let currentUser = null;
    let movieStore = new Map();
    let userActions = new Map();
    let watchlistCache = [];
    let selectedWatchlistBoard = "ALL";
    let watchlistSortBy = "recent";
    let watchlistSortOrder = "desc";
    let watchlistFormatFilter = "all";
    let watchlistSearchQuery = "";
    let chatHistory = [];
    let chatInitialized = false;

    // Post-Login Setup State
    let setupLangs = new Set(["en", "ml"]);
    let setupVibes = new Set(["mind_bending", "gritty_crime"]);
    let setupPickedAnchors = new Set();

    // Swipe Deck State (Mindless Discovery & Calibration)
    let deckQueue = [];
    let deckApprovedCount = 0;
    let deckRejectedCount = 0;
    let deckLoadingPromise = null;
    let activeMatchedCard = null;
    let isDragging = false;
    let dragStartX = 0;
    let dragCurrentX = 0;

    // Demo Mode Tracking
    let demoSwipesCount = 0;
    let demoChatCount = 0;

    // Explore Catalog State
    let exploreLang = "all";
    let exploreGenre = "ALL";
    let exploreFormat = "all";
    let exploreSearch = "";
    let explorePage = 1;
    let exploreLoading = false;

    function getFormatTag(m) {
      if (!m) return "FILM";
      if (m.format_tag) return m.format_tag;
      const genres = formatGenres(m.genres);
      const id = Number(m.tmdb_id || 0);
      if (genres.includes("Anime")) return "ANIME";
      if (genres.includes("K-Drama")) return "K-DRAMA";
      if (genres.includes("TV Series") || id >= 100000000) return "SERIES";
      return "FILM";
    }

    function getReleaseInfo(m) {
      if (!m) {
        return { isReleased: null, badge: "Status Unknown", dateLabel: "Release details unavailable", year: "????" };
      }
      const rawDate = (m.release_date || "").trim();
      const rawStatus = (m.status || "").trim();
      let isFuture = false;
      let formattedDate = m.formatted_release_date || "";
      const displayYear = rawDate ? rawDate.substring(0, 4) : "????";

      if (rawDate && rawDate.length >= 4) {
        try {
          const parsed = new Date(rawDate);
          if (!isNaN(parsed.getTime())) {
            const now = new Date();
            isFuture = parsed > now;
            if (!formattedDate) {
              formattedDate = parsed.toLocaleDateString("en-US", {
                year: "numeric",
                month: "long",
                day: "numeric"
              });
            }
          }
        } catch (e) {
          if (!formattedDate) formattedDate = rawDate;
        }
      }

      const unreleasedStatuses = ["in production", "post production", "planned", "rumored", "upcoming", "pilot"];
      const isExplicitlyUnreleased = unreleasedStatuses.includes(rawStatus.toLowerCase());
      const isUnreleased = isFuture || isExplicitlyUnreleased || m.is_released === false;

      if (isUnreleased) {
        return {
          isReleased: false,
          badge: "Upcoming",
          badgeClass: "badge-upcoming",
          dateLabel: formattedDate ? `Releasing on ${formattedDate}` : (rawStatus || "Release date to be announced"),
          shortLabel: formattedDate ? `Upcoming · ${displayYear}` : "Upcoming",
          year: displayYear,
          formattedDate: formattedDate
        };
      } else if (rawDate) {
        return {
          isReleased: true,
          badge: "Released",
          badgeClass: "badge-released",
          dateLabel: formattedDate ? `Released on ${formattedDate}` : (displayYear !== "????" ? `Released in ${displayYear}` : "Released"),
          shortLabel: `Released · ${displayYear}`,
          year: displayYear,
          formattedDate: formattedDate
        };
      } else {
        return {
          isReleased: null,
          badge: "Status Unknown",
          badgeClass: "badge-unknown",
          dateLabel: "Release details unavailable",
          shortLabel: "Cinema",
          year: displayYear,
          formattedDate: ""
        };
      }
    }

    function formatGenres(genres, limit = 0) {
      if (!genres) return [];
      let list = [];
      if (Array.isArray(genres)) {
        list = genres.map(g => (typeof g === "object" && g !== null) ? (g.name || "") : String(g)).map(s => s.trim()).filter(Boolean);
      } else if (typeof genres === "string") {
        const cleaned = genres.replace(/^[\{\[]|[\}\]]$/g, "");
        list = cleaned.split(/[,·|]/).map(s => s.replace(/["']/g, "").trim()).filter(Boolean);
      }
      return limit > 0 ? list.slice(0, limit) : list;
    }

    function getGenreDisplay(genres, limit = 2) {
      const list = formatGenres(genres, limit);
      return list.length ? list.join(" · ") : "Cinema";
    }

    /* ===== TOAST NOTIFICATIONS ===== */
    function showToast(msg, type = "info") {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.className = `toast show toast-${type}`;
      setTimeout(() => { el.className = `toast toast-${type}`; }, 2800);
    }

    /* ===== TOP LEVEL VIEW ROUTER ===== */
    function showTopView(viewId) {
      ["authView", "setupView", "appShell"].forEach(id => {
        document.getElementById(id).classList.toggle("hidden", id !== viewId);
      });
      const mob = document.getElementById("mobileBottomNav");
      if (mob) {
        mob.classList.toggle("hidden", viewId !== "appShell");
      }
    }

    /* =====================================================
       1. STRICT MINIMAL AUTH GATE (WITH PASSWORD)
    ===================================================== */
    function setAuthMode(mode) {
      authMode = mode;
      document.getElementById("authTabLogin").classList.toggle("active", mode === "login");
      document.getElementById("authTabSignup").classList.toggle("active", mode === "signup");
      const confirmGroup = document.getElementById("authConfirmPasswordGroup");
      if (confirmGroup) confirmGroup.classList.toggle("hidden", mode !== "signup");
      document.getElementById("authSubmitBtn").querySelector("span").textContent = mode === "signup" ? "Create Account" : "Sign In";
    }

    async function submitMinimalAuth() {
      const userInput = document.getElementById("authUsernameInput");
      const passInput = document.getElementById("authPasswordInput");
      const confirmInput = document.getElementById("authConfirmPasswordInput");

      const username = userInput.value.trim().toLowerCase();
      const password = passInput.value.trim();

      if (username.length < 2) return showToast("Enter a valid username (min 2 characters).", "error");
      if (password.length < 4) return showToast("Password must be at least 4 characters.", "error");

      if (authMode === "signup") {
        const confirmPass = confirmInput ? confirmInput.value.trim() : "";
        if (password !== confirmPass) {
          return showToast("Passwords do not match.", "error");
        }
      }

      const btn = document.getElementById("authSubmitBtn");
      btn.disabled = true;
      btn.querySelector("span").textContent = "Authenticating…";

      const endpoint = (authMode === "signup") ? "/auth/signup" : "/auth/login";

      try {
        const res = await fetch(`${API_BASE}${endpoint}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username, password }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Authentication failed");

        clearSessionState(false);
        currentUser = data;
        currentUser.is_demo = false;
        localStorage.setItem("nextmovie_user", JSON.stringify(currentUser));
        routeUserGate();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.querySelector("span").textContent = authMode === "signup" ? "Create Account" : "Sign In";
      }
    }

    async function enterDemoMode() {
      try {
        const res = await fetch(`${API_BASE}/auth/demo`, { method: "POST" });
        const data = await res.json();
        clearSessionState(false);
        currentUser = data;
        currentUser.is_demo = true;
        localStorage.setItem("nextmovie_user", JSON.stringify(currentUser));
        showToast("Entered Demo Preview Mode (Limited Setups)", "info");
        routeUserGate();
      } catch (err) {
        showToast("Error entering demo: " + err.message, "error");
      }
    }

    /* ===== SESSION RESET & LOGOUT (PREVENT USER CROSS-TALK) ===== */
    function clearSessionState(fullLogout = false) {
      chatHistory = [];
      chatInitialized = false;
      if (typeof cineBuddySeenIds !== "undefined") cineBuddySeenIds.clear();
      const chatBox = document.getElementById("conciergeChatMessages");
      if (chatBox) chatBox.innerHTML = "";
      const guidedContainer = document.getElementById("guidedMatchContainer");
      if (guidedContainer) {
        guidedContainer.innerHTML = "";
        guidedContainer.classList.add("hidden");
      }
      if (typeof guidedSeenIds !== "undefined") guidedSeenIds.clear();
      lastGuidedParams = null;

      setupLangs = new Set(["en", "ml"]);
      setupVibes = new Set(["mind_bending", "gritty_crime"]);
      setupPickedAnchors = new Set();
      const setupPicksEl = document.getElementById("setupPicksCount");
      if (setupPicksEl) setupPicksEl.textContent = "0";
      const setupFinishEl = document.getElementById("setupFinishBtn");
      if (setupFinishEl) setupFinishEl.disabled = true;

      exploreSearch = "";
      const expInput = document.getElementById("exploreSearchInput");
      if (expInput) expInput.value = "";
      handleExploreSearchInput("");

      watchlistCache = [];
      const wlGrid = document.getElementById("watchlistGrid");
      if (wlGrid) wlGrid.innerHTML = "";
      const expGrid = document.getElementById("exploreGrid");
      if (expGrid) expGrid.innerHTML = "";
      if (typeof cleanupActiveCardListeners === "function") cleanupActiveCardListeners();
      deckQueue = [];
      deckLoadingPromise = null;
      deckApprovedCount = 0;
      deckRejectedCount = 0;
      userActions.clear();
      const approvedCountEl = document.getElementById("deckApprovedCount");
      if (approvedCountEl) approvedCountEl.textContent = "0";
      const rejectedCountEl = document.getElementById("deckRejectedCount");
      if (rejectedCountEl) rejectedCountEl.textContent = "0";
      demoSwipesCount = 0;
      demoChatCount = 0;
      if (fullLogout) {
        currentUser = null;
        localStorage.removeItem("nextmovie_user");
        document.getElementById("authUsernameInput").value = "";
        document.getElementById("authPasswordInput").value = "";
        if (document.getElementById("authConfirmPasswordInput")) {
          document.getElementById("authConfirmPasswordInput").value = "";
        }
      }
    }

    function logout() {
      clearSessionState(true);
      setAuthMode("login");
      showTopView("authView");
      showToast("Signed out. Your taste profile remains saved in the database.", "info");
    }

    function routeUserGate() {
      if (!currentUser) return showTopView("authView");

      const demoBanner = document.getElementById("demoTeaserBanner");
      if (demoBanner) {
        demoBanner.classList.toggle("hidden", !currentUser.is_demo);
      }

      const pwSidebar = document.getElementById("btnChangePasswordSidebar");

      if (currentUser.is_demo) {
        if (pwSidebar) pwSidebar.style.display = "none";

        const nameEl = document.getElementById("sidebarUsername");
        if (nameEl) nameEl.textContent = "Guest Preview";
        const subEl = document.getElementById("sidebarUserSub");
        if (subEl) subEl.textContent = "Demo Session";
        const av1 = document.getElementById("sidebarAvatar");
        if (av1) av1.textContent = "G";

        showTopView("appShell");
        initSidebarState();
        switchPage("concierge");
        setTimeout(() => { if (!deckQueue.length) fetchDeckCandidates(10); }, 400);
        return;
      }

      if (!currentUser.is_demo && !currentUser.access_token) {
        clearSessionState(true);
        showTopView("authView");
        return;
      }

      if (pwSidebar) pwSidebar.style.display = "flex";

      // Check if registered user needs post-login preference setup
      if (currentUser.needs_onboarding) {
        showTopView("setupView");
        initSetupWizard();
      } else {
        const nameEl = document.getElementById("sidebarUsername");
        if (nameEl) nameEl.textContent = currentUser.username;
        const subEl = document.getElementById("sidebarUserSub");
        if (subEl) subEl.textContent = "Taste Profile Active";
        const initial = currentUser.username.charAt(0).toUpperCase();
        const av1 = document.getElementById("sidebarAvatar");
        if (av1) av1.textContent = initial;

        showTopView("appShell");
        initSidebarState();
        switchPage("concierge");
        setTimeout(() => { if (!deckQueue.length) fetchDeckCandidates(10); }, 400);
      }
    }

    /* ===== SIDE PANEL MINIMISE / COLLAPSE ===== */
    function toggleSidebarCollapse() {
      const shell = document.getElementById("appShell");
      if (!shell) return;
      const isCollapsed = shell.classList.toggle("sidebar-collapsed");
      localStorage.setItem("nextmovie_sidebar_collapsed", isCollapsed ? "true" : "false");
      updateSidebarToggleIcons(isCollapsed);
    }

    function updateSidebarToggleIcons(isCollapsed) {
      const btn = document.getElementById("sidebarCollapseBtn");
      if (btn) btn.title = isCollapsed ? "Expand Side Panel" : "Minimise Side Panel";
      const icon = document.getElementById("sidebarCollapseIcon");
      if (icon) {
        if (isCollapsed) {
          icon.innerHTML = `<rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="9" y1="3" x2="9" y2="21"/><path d="m11 9 3 3-3 3"/>`;
        } else {
          icon.innerHTML = `<rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="9" y1="3" x2="9" y2="21"/><path d="m14 9-3 3 3 3"/>`;
        }
      }
    }

    function initSidebarState() {
      const saved = localStorage.getItem("nextmovie_sidebar_collapsed");
      if (saved === "true") {
        const shell = document.getElementById("appShell");
        if (shell) shell.classList.add("sidebar-collapsed");
        updateSidebarToggleIcons(true);
      }
    }

    /* ===== PASSWORD MANAGEMENT MODAL ===== */
    function openChangePasswordModal() {
      if (!currentUser || currentUser.is_demo) {
        showToast("Password change is only available for registered accounts.", "info");
        return;
      }
      document.getElementById("currentPasswordInput").value = "";
      document.getElementById("newPasswordInput").value = "";
      document.getElementById("confirmNewPasswordInput").value = "";
      document.getElementById("changePasswordModal").classList.remove("hidden");
      setTimeout(() => {
        const inp = document.getElementById("currentPasswordInput");
        if (inp) inp.focus();
      }, 50);
    }

    function closeChangePasswordModal() {
      const modal = document.getElementById("changePasswordModal");
      if (modal) modal.classList.add("hidden");
    }

    async function submitChangePassword() {
      const currentPassword = document.getElementById("currentPasswordInput").value;
      const newPassword = document.getElementById("newPasswordInput").value;
      const confirmPassword = document.getElementById("confirmNewPasswordInput").value;

      if (!currentPassword) {
        showToast("Please enter your current password.", "error");
        return;
      }
      if (!newPassword || newPassword.length < 4) {
        showToast("New password must be at least 4 characters long.", "error");
        return;
      }
      if (newPassword !== confirmPassword) {
        showToast("New passwords do not match.", "error");
        return;
      }

      const btn = document.getElementById("btnSubmitChangePassword");
      btn.disabled = true;
      const span = btn.querySelector("span");
      const prevText = span ? span.textContent : "";
      if (span) span.textContent = "Updating…";

      try {
        const res = await authFetch(`${API_BASE}/auth/change-password`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: currentUser.user_id,
            current_password: currentPassword,
            new_password: newPassword,
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Failed to update password");

        closeChangePasswordModal();
        showToast("Password changed successfully!", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
        if (span) span.textContent = prevText || "Update Password";
      }
    }

    /* =====================================================
       2. POST-FIRST-LOGIN SETUP FLOW
    ===================================================== */
    function initSetupWizard() {
      proceedSetupStep(1);
      renderSetupLangs();
      renderSetupVibes();
      loadSetupAnchors();
    }

    function proceedSetupStep(stepNum) {
      [1, 2, 3].forEach(s => {
        document.getElementById(`setupStep${s}`).classList.toggle("hidden", s !== stepNum);
        document.getElementById(`setupStepPill${s}`).classList.toggle("active", s <= stepNum);
      });
    }

    function renderSetupLangs() {
      const grid = document.getElementById("setupLangGrid");
      grid.innerHTML = REGIONAL_INDUSTRIES.map(l => `
        <div class="setup-item ${setupLangs.has(l.code) ? 'selected' : ''}" onclick="toggleSetupLang('${l.code}', this)">
          <div class="iso-chip" style="width:fit-content; margin-bottom:2px;">${l.code.toUpperCase()}</div>
          <div class="setup-item-title">${l.name}</div>
          <div class="setup-item-sub">${l.industry}</div>
        </div>
      `).join("");
    }

    function toggleSetupLang(code, el) {
      if (setupLangs.has(code)) {
        if (setupLangs.size > 1) {
          setupLangs.delete(code);
          el.classList.remove("selected");
        } else {
          showToast("Select at least one cinema industry.", "info");
        }
      } else {
        setupLangs.add(code);
        el.classList.add("selected");
      }
    }

    function renderSetupVibes() {
      const grid = document.getElementById("setupVibeGrid");
      grid.innerHTML = CURATED_VIBES.map(v => `
        <div class="setup-item ${setupVibes.has(v.id) ? 'selected' : ''}" onclick="toggleSetupVibe('${v.id}', this)">
          <div class="setup-item-title">${v.name}</div>
          <div class="setup-item-sub">${v.sub}</div>
        </div>
      `).join("");
    }

    function toggleSetupVibe(id, el) {
      if (setupVibes.has(id)) {
        setupVibes.delete(id);
        el.classList.remove("selected");
      } else {
        setupVibes.add(id);
        el.classList.add("selected");
      }
    }

    async function loadSetupAnchors() {
      const grid = document.getElementById("setupAnchorGrid");
      try {
        const res = await fetch(`${API_BASE}/movies/onboarding?limit=30`);
        const data = await res.json();
        grid.innerHTML = (data.results || []).map(m => `
          <div class="setup-item" id="anchor-${m.tmdb_id}" style="padding:6px; text-align:center;" onclick="toggleSetupAnchor(${m.tmdb_id})">
            <img src="${TMDB_IMG}${m.poster_path}" style="width:100%; aspect-ratio:2/3; object-fit:cover; border-radius:6px; margin-bottom:4px;" />
            <div style="font-size:0.75rem; font-weight:700; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${m.title}</div>
            <div style="font-size:0.68rem; color:var(--gold); font-weight:700; display:flex; align-items:center; justify-content:center;">${starIcon(10)}${Number(m.vote_average || 0).toFixed(1)}</div>
          </div>
        `).join("");
      } catch (err) {
        showToast("Error loading anchor movies: " + err.message, "error");
      }
    }

    function toggleSetupAnchor(tmdbId) {
      const card = document.getElementById(`anchor-${tmdbId}`);
      if (setupPickedAnchors.has(tmdbId)) {
        setupPickedAnchors.delete(tmdbId);
        card.classList.remove("selected");
      } else {
        setupPickedAnchors.add(tmdbId);
        card.classList.add("selected");
      }
      document.getElementById("setupPicksCount").textContent = setupPickedAnchors.size;
      document.getElementById("setupFinishBtn").disabled = setupPickedAnchors.size < 3;
    }

    async function finishPreferenceSetup() {
      const btn = document.getElementById("setupFinishBtn");
      btn.disabled = true;
      btn.querySelector("span").textContent = "Persisting taste vectors…";

      try {
        const res = await authFetch(`${API_BASE}/users/${currentUser.user_id}/preferences`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            preferred_languages: Array.from(setupLangs),
            vibes: Array.from(setupVibes),
            liked_tmdb_ids: Array.from(setupPickedAnchors),
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Setup persistence failed");

        currentUser.needs_onboarding = false;
        currentUser.preferred_languages = data.preferred_languages;
        localStorage.setItem("nextmovie_user", JSON.stringify(currentUser));
        showToast("Taste profile calibrated and persisted! Welcome.", "success");
        routeUserGate();
      } catch (err) {
        showToast(err.message, "error");
        btn.disabled = false;
        btn.querySelector("span").textContent = "Complete Calibration & Launch";
      }
    }

    /* =====================================================
       3. NAVIGATION (RECOMMENDATION-FIRST STRUCTURE)
    ===================================================== */
    function switchPage(page) {
      ["Concierge", "Deck", "Explore", "Watchlist"].forEach(name => {
        const key = name.toLowerCase();
        const pageEl = document.getElementById(`page${name}`);
        const navEl = document.getElementById(`nav${name}`);
        const mobEl = document.getElementById(`mobNav${name}`);
        if (pageEl) pageEl.classList.toggle("hidden", key !== page);
        if (navEl) navEl.classList.toggle("active", key === page);
        if (mobEl) mobEl.classList.toggle("active", key === page);
      });

      const topBar = document.getElementById("universalTopBar");
      if (topBar) topBar.classList.toggle("hidden", page === "deck");

      if (page === "deck") {
        initDeckView();
      } else if (page === "explore") {
        initExploreView();
      } else if (page === "watchlist") {
        loadWatchlist();
      } else if (page === "concierge") {
        initConciergeChat();
      }
      window.scrollTo({ top: 0, behavior: "smooth" });
    }

    /* =====================================================
       4. CINEBUDDY (FILM GUIDE & CONVERSATIONAL ENGINE)
    ===================================================== */
    let guidedSeenIds = new Set();
    let lastGuidedParams = null;
    let cineBuddySeenIds = new Set();

    function initConciergeChat() {
      if (chatInitialized) return;
      chatInitialized = true;
      const initialName = (currentUser && currentUser.is_demo) ? "Guest" : ((currentUser && currentUser.username) || "there");
      appendAiMessage(
        `### Hi ${escapeHtml(initialName)}!\n\n` +
        `I'm **CineBuddy**, your personal movie and show guide. Tell me what kind of story you feel like watching tonight, or ask for recommendations in any language.\n\n` +
        `You can also pick your mood in the matchmaker above, or tap one of the quick ideas below:`,
        [
          { label: "Feel-Good Movies", query: "Recommend feel-good comforting movies to relax" },
          { label: "Suspense Thrillers", query: "Best edge-of-seat suspense thrillers with great plot twists" },
          { label: "Malayalam Mystery Movies", query: "Top acclaimed Malayalam mystery crime thrillers" },
          { label: "Binge-Worthy Series", query: "Addictive TV series you cannot stop watching" },
          { label: "Top Anime & K-Dramas", query: "Best beginner-friendly anime and romantic K-dramas" },
        ]
      );
    }

    async function triggerFastDecision(isRegen = false) {
      const mood = document.getElementById("guidedMoodSelect").value;
      const language = document.getElementById("guidedLangSelect").value;
      const company = document.getElementById("guidedCompanySelect").value;
      const format = document.getElementById("guidedFormatSelect") ? document.getElementById("guidedFormatSelect").value : "all";

      const currentParamsKey = `${mood}|${language}|${company}|${format}`;
      if (!isRegen || lastGuidedParams !== currentParamsKey) {
        guidedSeenIds.clear();
        lastGuidedParams = currentParamsKey;
      }

      const container = document.getElementById("guidedMatchContainer");
      container.classList.remove("hidden");
      container.innerHTML = `
        <div class="match-dossier-card" style="justify-content:center; padding:32px;">
          <div style="color:var(--text-muted); font-size:0.9rem;">${isRegen ? 'Finding another match for you…' : 'CineBuddy is calibrating your match…'}</div>
        </div>
      `;

      try {
        const res = await fetch(`${API_BASE}/recommend/guided`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: currentUser ? currentUser.user_id : null,
            mood: mood,
            language: language,
            company: company,
            format: format,
            exclude_ids: Array.from(guidedSeenIds),
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Could not surface a match");

        if (data.primary_match) {
          guidedSeenIds.add(data.primary_match.tmdb_id);
        }
        renderGuidedMatchResult(data);
      } catch (err) {
        container.innerHTML = `
          <div class="match-dossier-card" style="border-color:rgba(239,68,68,0.3);">
            <div>${escapeHtml(err.message)}</div>
          </div>
        `;
      }
    }

    function renderGuidedMatchResult(data) {
      const pm = data.primary_match;
      movieStore.set(pm.tmdb_id, pm);
      const rel = getReleaseInfo(pm);
      const container = document.getElementById("guidedMatchContainer");
      const poster = pm.poster_path ? `${TMDB_IMG}${pm.poster_path}` : "";
      const year = rel.year;
      const rating = Number(pm.vote_average || 0).toFixed(1);
      const langUpper = (pm.original_language || "EN").toUpperCase();
      const formatTag = getFormatTag(pm);
      const genresList = formatGenres(pm.genres);
      const genreDisplay = genresList.length ? genresList.join(" · ") : "Cinema";
      const genrePills = genresList.map(g => `<span class="iso-chip" style="color:var(--text); border-color:rgba(255,255,255,0.18); font-size:0.75rem;">${escapeHtml(g)}</span>`).join("");

      const runnersUp = data.runners_up || [];
      const runnersUpHtml = runnersUp.length ? `
        <div style="margin-top:16px; padding-top:14px; border-top:1px solid var(--border);">
          <div style="font-size:0.74rem; font-weight:800; text-transform:uppercase; letter-spacing:0.08em; color:var(--text-sub); margin-bottom:10px;">Alternative Matches</div>
          <div class="chat-movie-strip" style="margin-top:0;">
            ${runnersUp.map(r => {
              movieStore.set(r.tmdb_id, r);
              const rRel = getReleaseInfo(r);
              return `
                <div class="chat-movie-card" onclick="openMovieDrawer(${r.tmdb_id})">
                  <div style="position:relative;">
                    <img src="${TMDB_IMG}${r.poster_path}" style="width:100%; aspect-ratio:2/3; object-fit:cover; display:block;" />
                    <div class="rating-badge" style="top:6px; right:6px; font-size:0.68rem; padding:2px 6px;">${starIcon(10)}${Number(r.vote_average || 0).toFixed(1)}</div>
                    ${!rRel.isReleased ? `<div class="upcoming-badge" style="bottom:4px; left:4px; font-size:0.55rem; padding:1px 5px;">Upcoming</div>` : ''}
                  </div>
                  <div style="padding:6px 8px;">
                    <div style="font-size:0.75rem; font-weight:700; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(r.title)}</div>
                    <div style="font-size:0.68rem; color:var(--text-muted);">${!rRel.isReleased ? '<span style="color:#fbbf24; font-weight:700;">Upcoming</span> · ' : ''}${rRel.year} · ${getFormatTag(r)}</div>
                  </div>
                </div>
              `;
            }).join("")}
          </div>
        </div>
      ` : "";

      container.innerHTML = `
        <div class="match-dossier-card" style="flex-direction:column; gap:0;">
          <div style="display:flex; gap:24px; flex-wrap:wrap;">
            <div style="position:relative; flex-shrink:0;">
              <img class="match-dossier-poster" src="${poster}" alt="${escapeHtml(pm.title)}" onclick="openMovieDrawer(${pm.tmdb_id})" />
              ${!rel.isReleased ? `<div class="upcoming-badge" style="bottom:8px; left:8px;">Upcoming</div>` : ''}
            </div>
            <div class="match-dossier-content">
              <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                <span class="match-score-badge">Top Match</span>
                <span class="iso-chip" style="color:${rel.isReleased ? '#34d399' : '#fbbf24'}; border-color:${rel.isReleased ? 'rgba(52,211,153,0.4)' : 'rgba(251,191,36,0.4)'}; font-weight:700;">
                  ${rel.badge} · ${escapeHtml(rel.dateLabel)}
                </span>
                <span class="iso-chip">${langUpper}</span>
                <span class="iso-chip" style="color:var(--gold); border-color:rgba(212,175,55,0.4);">${formatTag}</span>
                ${genrePills}
              </div>
              <h2 style="font-size:1.6rem; color:#fff; cursor:pointer;" onclick="openMovieDrawer(${pm.tmdb_id})">${escapeHtml(pm.title)} <span style="font-weight:400; color:var(--text-muted);">(${year})</span></h2>
              <div style="font-size:0.82rem; color:var(--gold); font-weight:700;">Rating: ${rating} / 10 · ${genreDisplay}</div>
              <div class="match-rationale-box">${escapeHtml(data.rationale)}</div>
              <p style="font-size:0.82rem; color:rgba(255,255,255,0.7); line-height:1.5;">${escapeHtml(pm.overview || 'Great recommendation matching what you asked for.')}</p>
              <div style="display:flex; gap:10px; margin-top:8px; flex-wrap:wrap;">
                <button class="btn-primary" onclick="openMovieDrawer(${pm.tmdb_id})">View Details</button>
                <button class="btn-secondary" onclick="saveToWatchlist(${pm.tmdb_id})">Save to Watchlist</button>
                <button class="btn-secondary" onclick="triggerFastDecision(true)" style="display:inline-flex; align-items:center; gap:6px;" title="Find another recommendation">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>
                  <span>Get Another Match</span>
                </button>
              </div>
            </div>
          </div>
          ${runnersUpHtml}
        </div>
      `;
      container.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function executeUniversalSearch() {
      const q = document.getElementById("globalSearch").value.trim();
      if (!q) return;

      const pageExploreEl = document.getElementById("pageExplore");
      const isExploreVisible = pageExploreEl && !pageExploreEl.classList.contains("hidden");

      if (isExploreVisible) {
        const expInput = document.getElementById("exploreSearchInput");
        if (expInput) expInput.value = q;
        executeExploreSearch();
      } else {
        const isQueryConversational = q.split(" ").length > 5 || /(why|how|who|what|recommend|suggest|tell)/i.test(q);
        if (isQueryConversational) {
          switchPage("concierge");
          document.getElementById("conciergeChatInput").value = q;
          handleConciergeChatSubmit();
        } else {
          exploreSearch = q;
          const expInput = document.getElementById("exploreSearchInput");
          if (expInput) expInput.value = q;
          handleExploreSearchInput(q);
          switchPage("explore");
        }
      }
    }

    function executeConciergeSearch() {
      executeUniversalSearch();
    }

    function executeChatPrompt(q) {
      document.getElementById("conciergeChatInput").value = q;
      handleConciergeChatSubmit();
    }

    async function handleConciergeChatSubmit() {
      const input = document.getElementById("conciergeChatInput");
      const text = input.value.trim();
      if (!text) return;
      input.value = "";

      appendUserMessage(text);
      chatHistory.push({ role: "user", content: text });

      // Demo restrictions check
      if (currentUser && currentUser.is_demo) {
        demoChatCount++;
        if (demoChatCount > 2) {
          setTimeout(() => {
            appendAiMessage(
              "### Demo Preview Limit Reached\n\nYou have reached the preview inquiry limit for CineBuddy. To engage in unlimited cinematic discussions, unearth obscure regional masterpieces, and build your permanent taste profile, please create your free account.",
              [
                { label: "Create Free Account", query: "sign up" }
              ],
              []
            );
          }, 350);
          return;
        }
      }

      try {
        const seenArray = Array.from(cineBuddySeenIds);
        const res = await fetch(`${API_BASE}/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: currentUser ? currentUser.user_id : null,
            message: text,
            history: chatHistory.slice(-10),
            preferred_languages: (currentUser && currentUser.preferred_languages) || ["en", "ml"],
            seen_ids: seenArray,
          }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "CineBuddy request failed");
        if (data.movies && data.movies.length) {
          data.movies.forEach(m => {
            cineBuddySeenIds.add(m.tmdb_id);
            movieStore.set(m.tmdb_id, m);
          });
        }
        chatHistory.push({ role: "assistant", content: data.reply });
        appendAiMessage(data.reply, data.suggested_chips || [], data.movies || []);
      } catch (err) {
        appendAiMessage(`Encountered an issue: ${err.message}. Please try again.`);
      }
    }

    function appendUserMessage(text) {
      const box = document.getElementById("conciergeChatMessages");
      box.insertAdjacentHTML("beforeend", `
        <div class="chat-msg user">
          <div class="chat-bubble">${escapeHtml(text)}</div>
        </div>
      `);
      box.scrollTop = box.scrollHeight;
    }

    function appendAiMessage(text, chips = [], movies = []) {
      const box = document.getElementById("conciergeChatMessages");
      const htmlText = renderMarkdown(escapeHtml(text));

      let moviesHtml = "";
      if (movies && movies.length) {
        moviesHtml = `
          <div class="chat-movie-strip">
            ${movies.slice(0, 4).map(m => {
              movieStore.set(m.tmdb_id, m);
              const rel = getReleaseInfo(m);
              return `
              <div class="chat-movie-card" onclick="openMovieDrawer(${m.tmdb_id})">
                <div style="position:relative;">
                  <img src="${TMDB_IMG}${m.poster_path}" style="width:100%; aspect-ratio:2/3; object-fit:cover; display:block;" />
                  <div class="rating-badge" style="top:6px; right:6px; font-size:0.68rem; padding:2px 6px;">${starIcon(10)}${Number(m.vote_average || 0).toFixed(1)}</div>
                  ${!rel.isReleased ? `<div class="upcoming-badge" style="bottom:4px; left:4px; font-size:0.55rem; padding:1px 5px;">Upcoming</div>` : ''}
                </div>
                <div style="padding:6px 8px;">
                  <div style="font-size:0.75rem; font-weight:700; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(m.title)}</div>
                  <div style="font-size:0.68rem; color:var(--text-muted);">${!rel.isReleased ? '<span style="color:#fbbf24; font-weight:700;">Upcoming</span> · ' : ''}${rel.year} · ${getGenreDisplay(m.genres, 1)}</div>
                </div>
              </div>
            `;}).join("")}
          </div>
        `;
      }

      let chipsHtml = "";
      if (chips && chips.length) {
        chipsHtml = `
          <div class="chat-chips-row">
            ${chips.map(c => `
              <div class="chat-chip" data-query="${escapeHtml(c.query)}" onclick="${c.query === 'sign up' ? 'logout()' : 'executeChatPrompt(this.dataset.query)'}">${escapeHtml(c.label)}</div>
            `).join("")}
          </div>
        `;
      }

      box.insertAdjacentHTML("beforeend", `
        <div class="chat-msg assistant">
          <div class="chat-bubble">
            <div>${htmlText}</div>
            ${moviesHtml}
            ${chipsHtml}
          </div>
        </div>
      `);
      box.scrollTop = box.scrollHeight;
    }

    function resetChat() {
      chatHistory = [];
      cineBuddySeenIds.clear();
      document.getElementById("conciergeChatMessages").innerHTML = "";
      chatInitialized = false;
      initConciergeChat();
    }

    /* =====================================================
       5. "MATCH WITH YOUR FILM" SWIPE DECK LOGIC
    ===================================================== */
    function preloadDeckPosters(cards) {
      (cards || []).slice(0, 4).forEach(c => {
        if (c && c.poster_path) {
          const img = new Image();
          img.src = `${TMDB_IMG}${c.poster_path}`;
        }
      });
    }

    function renderDeckLoadingState() {
      const container = document.getElementById("deckCardStack");
      if (!container) return;
      container.innerHTML = `
        <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; height:100%; text-align:center; padding:30px; background:var(--surface); border:1px solid var(--border); border-radius:var(--r-2xl);">
          <div style="width:42px; height:42px; border-radius:50%; border:3px solid rgba(255,255,255,0.12); border-top-color:var(--accent); animation:spin 0.8s linear infinite; margin-bottom:14px;"></div>
          <h3 style="font-size:1.05rem; color:#fff; margin-bottom:4px;">Preparing Your Deck</h3>
          <p style="font-size:0.8rem; color:var(--text-muted);">Selecting tailored films and series...</p>
        </div>
      `;
    }

    async function initDeckView() {
      setupDeckHotkeys();
      if (deckQueue.length > 0) {
        renderDeckStack();
        if (deckQueue.length < 4) {
          fetchDeckCandidates(12);
        }
        return;
      }
      renderDeckLoadingState();
      await fetchDeckCandidates(12);
      renderDeckStack();
    }

    async function fetchDeckCandidates(batchLimit = 12) {
      if (deckLoadingPromise) return deckLoadingPromise;
      deckLoadingPromise = (async () => {
        try {
          const uid = currentUser ? currentUser.user_id : "demo";
          const res = await authFetch(`${API_BASE}/deck/candidates?user_id=${uid}&limit=${batchLimit}`);
          if (!res.ok) return;
          const data = await res.json();
          const incoming = (data.candidates || []).filter(c => !deckQueue.some(q => q.tmdb_id === c.tmdb_id));
          deckQueue.push(...incoming);
          preloadDeckPosters(deckQueue);
        } catch (err) {
          console.error("Error loading candidate deck:", err);
        } finally {
          deckLoadingPromise = null;
        }
      })();
      return deckLoadingPromise;
    }

    function renderDeckStack() {
      const container = document.getElementById("deckCardStack");
      if (!deckQueue.length) {
        container.innerHTML = `
          <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; height:100%; text-align:center; padding:30px; background:var(--surface); border:1px solid var(--border); border-radius:var(--r-2xl);">
            <div style="width:48px; height:48px; border-radius:50%; background:var(--surface-3); display:flex; align-items:center; justify-content:center; margin-bottom:14px;">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
            </div>
            <h3 style="font-size:1.15rem; color:#fff; margin-bottom:6px;">Deck Fully Calibrated</h3>
            <p style="font-size:0.84rem; color:var(--text-muted); margin-bottom:18px;">You've evaluated all active candidates in this cycle.</p>
            <button class="btn-primary" onclick="deckQueue=[]; renderDeckLoadingState(); fetchDeckCandidates(12).then(renderDeckStack)">Load Fresh Batch</button>
          </div>
        `;
        return;
      }

      container.innerHTML = "";
      const visible = deckQueue.slice(0, 3).reverse();

      visible.forEach((card, idx) => {
        const isTop = (idx === visible.length - 1);
        const cardEl = document.createElement("div");
        cardEl.className = "deck-card";
        cardEl.id = `deckCard-${card.tmdb_id}`;

        const depth = (visible.length - 1) - idx;
        const scale = 1 - depth * 0.04;
        const translateY = depth * 12;
        cardEl.style.transform = `translateY(${translateY}px) scale(${scale})`;
        cardEl.style.zIndex = idx + 1;

        movieStore.set(card.tmdb_id, card);
        const rel = getReleaseInfo(card);
        const posterUrl = card.poster_path ? `${TMDB_IMG}${card.poster_path}` : "";
        const year = rel.year;
        const rating = Number(card.vote_average || 0).toFixed(1);
        const langCode = (card.original_language || "en").toUpperCase();

        cardEl.innerHTML = `
          <div class="stamp-badge stamp-match" id="stampMatch-${card.tmdb_id}">APPROVE</div>
          <div class="stamp-badge stamp-pass" id="stampPass-${card.tmdb_id}">REJECT</div>
          <img class="deck-card-poster" src="${posterUrl}" alt="${escapeHtml(card.title)}" draggable="false" />
          <div class="rating-badge">${starIcon(11)}${rating}</div>
          <div class="lang-badge">${langCode}</div>
          <div class="format-badge">${getFormatTag(card)}</div>
          ${!rel.isReleased ? `<div class="upcoming-badge" style="bottom:auto; top:42px; left:10px;">UPCOMING</div>` : ''}
          <div class="deck-card-body">
            <div>
              <span class="why-chip">${escapeHtml(card.hook || 'Curator Choice')}</span>
              <div class="deck-card-title">
                <span style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${escapeHtml(card.title)}</span>
                <span style="font-size:0.8rem; font-weight:600; color:${!rel.isReleased ? '#fbbf24' : 'var(--text-muted)'};">${!rel.isReleased ? 'Upcoming · ' : ''}${year}</span>
              </div>
              <div class="deck-card-meta">${!rel.isReleased ? `<span style="color:#fbbf24; font-weight:700;">Upcoming</span> · ` : ''}${getGenreDisplay(card.genres, 3)} · ${year}</div>
              <p class="deck-card-overview">${escapeHtml(card.overview || 'Compelling cinema selection.')}</p>
            </div>
          </div>
        `;

        if (isTop) {
          attachCardDragListeners(cardEl, card);
        }
        container.appendChild(cardEl);
      });
    }

    let cleanupActiveCardListeners = null;
    let deckHotkeysInitialized = false;

    function attachCardDragListeners(el, card) {
      if (typeof cleanupActiveCardListeners === "function") {
        cleanupActiveCardListeners();
      }
      let currentX = 0;
      let hasMoved = false;

      const onStart = (e) => {
        isDragging = true;
        hasMoved = false;
        dragStartX = e.type.includes('touch') ? e.touches[0].clientX : e.clientX;
        currentX = dragStartX;
        el.style.transition = 'none';
      };

      const onMove = (e) => {
        if (!isDragging) return;
        currentX = e.type.includes('touch') ? e.touches[0].clientX : e.clientX;
        if (Math.abs(currentX - dragStartX) > 4) {
          hasMoved = true;
        }
        const diffX = currentX - dragStartX;
        const rot = diffX * 0.08;
        el.style.transform = `translate(${diffX}px, ${Math.abs(diffX) * 0.1}px) rotate(${rot}deg)`;

        const matchStamp = document.getElementById(`stampMatch-${card.tmdb_id}`);
        const passStamp = document.getElementById(`stampPass-${card.tmdb_id}`);

        if (diffX > 40) {
          if (matchStamp) matchStamp.style.opacity = Math.min(1, (diffX - 40) / 70);
          if (passStamp) passStamp.style.opacity = 0;
        } else if (diffX < -40) {
          if (passStamp) passStamp.style.opacity = Math.min(1, Math.abs(diffX + 40) / 70);
          if (matchStamp) matchStamp.style.opacity = 0;
        } else {
          if (matchStamp) matchStamp.style.opacity = 0;
          if (passStamp) passStamp.style.opacity = 0;
        }
      };

      const onEnd = () => {
        if (!isDragging) return;
        isDragging = false;
        const diffX = hasMoved ? (currentX - dragStartX) : 0;
        el.style.transition = 'transform 0.3s var(--ease), opacity 0.3s var(--ease)';

        if (diffX > 110) {
          cleanup();
          commitSwipe(card, "approve", "right");
        } else if (diffX < -110) {
          cleanup();
          commitSwipe(card, "reject", "left");
        } else {
          el.style.transform = 'translate(0, 0) rotate(0deg)';
          const matchStamp = document.getElementById(`stampMatch-${card.tmdb_id}`);
          const passStamp = document.getElementById(`stampPass-${card.tmdb_id}`);
          if (matchStamp) matchStamp.style.opacity = 0;
          if (passStamp) passStamp.style.opacity = 0;
        }
      };

      const cleanup = () => {
        el.removeEventListener('mousedown', onStart);
        window.removeEventListener('mousemove', onMove);
        window.removeEventListener('mouseup', onEnd);
        el.removeEventListener('touchstart', onStart);
        window.removeEventListener('touchmove', onMove);
        window.removeEventListener('touchend', onEnd);
        isDragging = false;
      };

      cleanupActiveCardListeners = cleanup;

      el.addEventListener('mousedown', onStart);
      window.addEventListener('mousemove', onMove);
      window.addEventListener('mouseup', onEnd);

      el.addEventListener('touchstart', onStart, { passive: true });
      window.addEventListener('touchmove', onMove, { passive: true });
      window.addEventListener('touchend', onEnd);
    }

    function triggerCardSwipe(action) {
      if (!deckQueue.length) return;
      if (typeof cleanupActiveCardListeners === "function") cleanupActiveCardListeners();
      const card = deckQueue[0];
      const dir = (action === 'approve') ? 'right' : 'left';
      commitSwipe(card, action, dir);
    }

    async function commitSwipe(card, action, direction) {
      if (currentUser && currentUser.is_demo) {
        demoSwipesCount++;
        if (demoSwipesCount > 4) {
          renderDemoLockedDeck();
          return;
        }
      }

      const el = document.getElementById(`deckCard-${card.tmdb_id}`);
      if (el) {
        if (direction === 'right') el.style.transform = 'translate(450px, 40px) rotate(22deg)';
        else el.style.transform = 'translate(-450px, 40px) rotate(-22deg)';
        el.style.opacity = '0';
      }

      deckQueue.shift();

      if (action === "approve") {
        deckApprovedCount++;
      } else {
        deckRejectedCount++;
      }
      updateDeckStats();

      // Fire backend learning to continuously refine taste embeddings
      authFetch(`${API_BASE}/deck/swipe`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: currentUser ? currentUser.user_id : "demo",
          tmdb_id: card.tmdb_id,
          action: action,
        }),
      }).catch(console.error);

      // On approval with high match percentage, trigger match celebration
      if (action === "approve" && (card.match_pct >= 85 || deckApprovedCount % 4 === 0)) {
        showMatchModal(card);
      }

      setTimeout(() => {
        if (currentUser && currentUser.is_demo && demoSwipesCount >= 4) {
          renderDemoLockedDeck();
        } else {
          renderDeckStack();
          if (deckQueue.length < 4) {
            fetchDeckCandidates();
          }
        }
      }, 240);
    }

    function updateDeckStats() {
      const appEl = document.getElementById("deckApprovedCount");
      if (appEl) appEl.textContent = deckApprovedCount;
      const rejEl = document.getElementById("deckRejectedCount");
      if (rejEl) rejEl.textContent = deckRejectedCount;
    }

    function renderDemoLockedDeck() {
      const container = document.getElementById("deckCardStack");
      container.innerHTML = `
        <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; height:100%; text-align:center; padding:30px; background:var(--surface); border:1px solid rgba(212,175,55,0.3); border-radius:var(--r-2xl);">
          <div style="width:48px; height:48px; border-radius:50%; background:var(--surface-3); display:flex; align-items:center; justify-content:center; margin-bottom:14px; color:var(--gold);">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
          </div>
          <span class="demo-badge-tag" style="margin-bottom:8px;">Demo Limit Reached</span>
          <h3 style="font-size:1.15rem; color:#fff; margin-bottom:6px;">Sample Swipe Limit Reached</h3>
          <p style="font-size:0.82rem; color:var(--text-muted); margin-bottom:18px; line-height:1.5;">You've evaluated 4 discovery cards in preview mode. Create a free cinephile account to unlock unlimited discovery, full watchlists, and live taste calibration.</p>
          <button class="btn-primary" onclick="logout()">Create Free Account</button>
        </div>
      `;
    }

    function showMatchModal(card) {
      activeMatchedCard = card;
      document.getElementById("modalMatchPoster").src = card.poster_path ? `${TMDB_IMG}${card.poster_path}` : "";
      document.getElementById("modalMatchTitle").textContent = `${card.title} (${card.match_pct}% Taste Match)`;
      const wlBtn = document.getElementById("modalWatchlistBtn");
      wlBtn.innerHTML = `<span>Bookmark to Watchlist</span>`;
      wlBtn.disabled = false;
      document.getElementById("matchCelebrationModal").classList.remove("hidden");
    }

    function closeMatchModal() {
      document.getElementById("matchCelebrationModal").classList.add("hidden");
      activeMatchedCard = null;
    }

    function addCurrentMatchToWatchlist() {
      if (!activeMatchedCard) return;
      saveToWatchlist(activeMatchedCard.tmdb_id);
      const btn = document.getElementById("modalWatchlistBtn");
      btn.innerHTML = `<span>Saved to Watchlist</span>`;
      btn.disabled = true;
      setTimeout(closeMatchModal, 1100);
    }

    function openCurrentMatchDossier() {
      if (!activeMatchedCard) return;
      const id = activeMatchedCard.tmdb_id;
      closeMatchModal();
      openMovieDrawer(id);
    }

    function openCurrentDeckDetails() {
      if (deckQueue.length) {
        openMovieDrawer(deckQueue[0].tmdb_id);
      }
    }

    function setupDeckHotkeys() {
      if (deckHotkeysInitialized) return;
      deckHotkeysInitialized = true;
      window.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
          closeDrawer();
          closeChangePasswordModal();
          closeMatchModal();
          return;
        }
        const deckPage = document.getElementById("pageDeck");
        if (!deckPage || deckPage.classList.contains("hidden")) return;
        if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

        if (e.key === 'ArrowLeft') {
          triggerCardSwipe('reject');
        } else if (e.key === 'ArrowRight') {
          triggerCardSwipe('approve');
        } else if (e.key === ' ') {
          e.preventDefault();
          openCurrentDeckDetails();
        }
      });
    }

    /* =====================================================
       6. SECONDARY EXPLORE CATALOG HUB
    ===================================================== */
    function initExploreView() {
      renderExploreIndustryBar();
      loadExploreCatalog(true);
    }

    function renderExploreIndustryBar() {
      const bar = document.getElementById("exploreIndustryBar");
      const list = [{ code: "all", name: "All Global" }, ...REGIONAL_INDUSTRIES];
      bar.innerHTML = list.map(l => `
        <span class="pill ${exploreLang === l.code ? 'selected' : ''}" onclick="filterExploreIndustry('${l.code}', this)">
          ${l.code !== 'all' ? `<span class="iso-chip" style="padding:1px 5px; font-size:0.64rem;">${l.code.toUpperCase()}</span>` : ''}
          ${l.name}
        </span>
      `).join("");
    }

    function filterExploreFormat(fmt, el) {
      exploreFormat = fmt;
      document.querySelectorAll("#exploreFormatBar .pill").forEach(p => p.classList.remove("selected"));
      if (el) el.classList.add("selected");
      loadExploreCatalog(true);
    }

    function handleExploreSearchInput(val) {
      const clearBtn = document.getElementById("exploreClearBtn");
      if (clearBtn) clearBtn.classList.toggle("hidden", !val.trim());
    }

    function executeExploreSearch() {
      const input = document.getElementById("exploreSearchInput");
      exploreSearch = input ? input.value.trim() : "";
      handleExploreSearchInput(exploreSearch);
      loadExploreCatalog(true);
    }

    function clearExploreSearch() {
      const input = document.getElementById("exploreSearchInput");
      if (input) input.value = "";
      exploreSearch = "";
      handleExploreSearchInput("");
      loadExploreCatalog(true);
    }

    function filterExploreIndustry(code, el) {
      exploreLang = code;
      document.querySelectorAll("#exploreIndustryBar .pill").forEach(p => p.classList.remove("selected"));
      el.classList.add("selected");
      loadExploreCatalog(true);
    }

    function filterExploreGenre(genre, el) {
      exploreGenre = genre;
      document.querySelectorAll("#exploreGenrePills .pill").forEach(p => p.classList.remove("selected"));
      el.classList.add("selected");
      loadExploreCatalog(true);
    }

    async function loadExploreCatalog(reset = false) {
      if (exploreLoading) return;
      exploreLoading = true;

      if (reset) {
        explorePage = 1;
        document.getElementById("exploreGrid").innerHTML = "";
      }

      // Demo limit check
      if (currentUser && currentUser.is_demo && explorePage > 1) {
        exploreLoading = false;
        showToast("Demo Preview: Sign in to browse all titles across cinema, series, and anime.", "info");
        return;
      }

      const sortBy = document.getElementById("exploreSortSelect").value;
      const rating = document.getElementById("exploreRatingFilter").value;
      const limit = (currentUser && currentUser.is_demo) ? 6 : 24;

      try {
        const params = new URLSearchParams({
          langs: exploreLang,
          genre: exploreGenre,
          format_type: exploreFormat,
          sort_by: sortBy,
          min_rating: rating,
          limit: limit,
          page: explorePage,
        });

        if (exploreSearch) {
          params.set("search", exploreSearch);
        }

        const res = await fetch(`${API_BASE}/movies/browse?${params.toString()}`);
        const data = await res.json();
        const movies = data.results || [];

        const countSuffix = exploreSearch ? ` matching "${escapeHtml(exploreSearch)}"` : "";
        document.getElementById("exploreResultsCount").textContent = `${movies.length} titles${countSuffix}`;

        const grid = document.getElementById("exploreGrid");
        const loadMoreBtn = document.getElementById("exploreLoadMoreBtn");
        if (reset && !movies.length) {
          document.getElementById("exploreResultsCount").textContent = `0 titles${countSuffix}`;
          if (loadMoreBtn) loadMoreBtn.classList.add("hidden");
          grid.innerHTML = `
            <div style="grid-column: 1 / -1; text-align:center; padding:50px 20px; background:var(--surface); border:1px solid var(--border); border-radius:var(--r-xl);">
              <h3 style="font-size:1.1rem; color:#fff; margin-bottom:6px;">No Matches Found</h3>
              <p style="font-size:0.82rem; color:var(--text-muted); margin-bottom:14px;">Try loosening your keyword, genre, or format filters.</p>
              <button class="btn-secondary" onclick="clearExploreSearch()">Reset Search</button>
            </div>
          `;
          return;
        }

        const html = movies.map(m => {
          movieStore.set(m.tmdb_id, m);
          const rel = getReleaseInfo(m);
          const poster = m.poster_path ? `${TMDB_IMG}${m.poster_path}` : "";
          const year = rel.year;
          const ratingVal = Number(m.vote_average || 0).toFixed(1);
          const langCode = (m.original_language || "en").toUpperCase();
          const formatTag = getFormatTag(m);

          return `
            <div class="movie-card" onclick="openMovieDrawer(${m.tmdb_id})">
              <div class="movie-poster-wrap">
                <img class="movie-poster" src="${poster}" alt="${escapeHtml(m.title)}" loading="lazy" />
                <div class="rating-badge">${starIcon(11)}${ratingVal}</div>
                <div class="lang-badge">${langCode}</div>
                <div class="format-badge">${formatTag}</div>
                ${!rel.isReleased ? `<div class="upcoming-badge">Upcoming</div>` : ''}
              </div>
              <div class="movie-card-info">
                <div class="movie-card-title">${escapeHtml(m.title)}</div>
                <div class="movie-card-sub">${!rel.isReleased ? `<span style="color:#fbbf24; font-weight:700;">Upcoming</span> · ` : ''}${year} · ${getGenreDisplay(m.genres, 2)}</div>
              </div>
            </div>
          `;
        }).join("");

        grid.insertAdjacentHTML("beforeend", html);
        const totalLoaded = grid.children.length;
        document.getElementById("exploreResultsCount").textContent = `${totalLoaded} title${totalLoaded === 1 ? '' : 's'}${countSuffix}`;
        if (loadMoreBtn) {
          loadMoreBtn.classList.toggle("hidden", movies.length < limit);
        }
      } catch (err) {
        showToast("Error loading catalog: " + err.message, "error");
      } finally {
        exploreLoading = false;
      }
    }

    function loadMoreExplore() {
      if (exploreLoading) return;
      if (currentUser && currentUser.is_demo) {
        showToast("Demo Preview: Full catalog navigation is reserved for registered cinephiles.", "info");
        return;
      }
      explorePage++;
      loadExploreCatalog(false);
    }

    /* =====================================================
       7. WATCHLIST LOGIC
    ===================================================== */
    async function loadWatchlist() {
      if (currentUser && currentUser.is_demo) {
        const grid = document.getElementById("watchlistGrid");
        grid.innerHTML = `
          <div style="grid-column: 1 / -1; text-align:center; padding:50px 20px; background:var(--surface); border:1px solid var(--border); border-radius:var(--r-xl);">
            <div style="width:48px; height:48px; border-radius:50%; background:var(--surface-3); display:flex; align-items:center; justify-content:center; margin: 0 auto 12px; color:var(--gold);">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>
            </div>
            <h3 style="font-size:1.15rem; color:#fff; margin-bottom:6px;">Watchlist Disabled in Demo Mode</h3>
            <p style="font-size:0.84rem; color:var(--text-muted); margin-bottom:18px;">Create your personal cinephile account to save films, organize custom boards, and track your cinema journey.</p>
            <button class="btn-primary" onclick="logout()">Create Free Account</button>
          </div>
        `;
        return;
      }

      try {
        const res = await authFetch(`${API_BASE}/users/${currentUser.user_id}/watchlist`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Failed to load watchlist");
        watchlistCache = data.results || [];
        updateWatchlistSortUI();
        renderWatchlist();
      } catch (err) {
        showToast("Error loading watchlist: " + err.message, "error");
      }
    }

    function setWatchlistSort(sortKey) {
      if (watchlistSortBy === sortKey) {
        watchlistSortOrder = (watchlistSortOrder === "asc") ? "desc" : "asc";
      } else {
        watchlistSortBy = sortKey;
        watchlistSortOrder = (sortKey === "title") ? "asc" : "desc";
      }
      updateWatchlistSortUI();
      renderWatchlist();
    }

    function toggleWatchlistSortOrder() {
      watchlistSortOrder = (watchlistSortOrder === "asc") ? "desc" : "asc";
      updateWatchlistSortUI();
      renderWatchlist();
    }

    function updateWatchlistSortUI() {
      const keys = ["recent", "rating", "title", "year"];
      keys.forEach(k => {
        const id = `wSort${k.charAt(0).toUpperCase() + k.slice(1)}`;
        const el = document.getElementById(id);
        if (el) el.classList.toggle("selected", watchlistSortBy === k);
      });

      const orderLabel = document.getElementById("wSortOrderLabel");
      if (orderLabel) {
        if (watchlistSortBy === "title") {
          orderLabel.textContent = (watchlistSortOrder === "asc") ? "A → Z ↓" : "Z → A ↑";
        } else if (watchlistSortBy === "year") {
          orderLabel.textContent = (watchlistSortOrder === "desc") ? "Newest First ↓" : "Oldest First ↑";
        } else if (watchlistSortBy === "rating") {
          orderLabel.textContent = (watchlistSortOrder === "desc") ? "Highest First ↓" : "Lowest First ↑";
        } else {
          orderLabel.textContent = (watchlistSortOrder === "desc") ? "Recently Added ↓" : "First Added ↑";
        }
      }
    }

    function filterWatchlistBoard(board, el) {
      selectedWatchlistBoard = board;
      document.querySelectorAll("#watchlistBoardPills .pill").forEach(p => p.classList.remove("selected"));
      if (el) el.classList.add("selected");
      renderWatchlist();
    }

    function filterWatchlistFormat(fmt, el) {
      watchlistFormatFilter = fmt;
      document.querySelectorAll("#watchlistFormatPills .pill").forEach(p => p.classList.remove("selected"));
      if (el) el.classList.add("selected");
      renderWatchlist();
    }

    function handleWatchlistSearch(val) {
      watchlistSearchQuery = val ? val.trim() : "";
      const clearBtn = document.getElementById("watchlistClearSearchBtn");
      if (clearBtn) clearBtn.classList.toggle("hidden", !watchlistSearchQuery);
      renderWatchlist();
    }

    function clearWatchlistSearch() {
      const input = document.getElementById("watchlistSearchInput");
      if (input) input.value = "";
      watchlistSearchQuery = "";
      const clearBtn = document.getElementById("watchlistClearSearchBtn");
      if (clearBtn) clearBtn.classList.add("hidden");
      renderWatchlist();
    }

    function resetWatchlistFilters() {
      watchlistSearchQuery = "";
      const input = document.getElementById("watchlistSearchInput");
      if (input) input.value = "";
      const clearBtn = document.getElementById("watchlistClearSearchBtn");
      if (clearBtn) clearBtn.classList.add("hidden");

      selectedWatchlistBoard = "ALL";
      document.querySelectorAll("#watchlistBoardPills .pill").forEach((p, idx) => p.classList.toggle("selected", idx === 0));

      watchlistFormatFilter = "all";
      document.querySelectorAll("#watchlistFormatPills .pill").forEach((p, idx) => p.classList.toggle("selected", idx === 0));

      watchlistSortBy = "recent";
      watchlistSortOrder = "desc";
      updateWatchlistSortUI();
      renderWatchlist();
    }

    function renderWatchlist() {
      if (!currentUser || currentUser.is_demo) return;
      const boards = JSON.parse(localStorage.getItem(`nextmovie_boards_${currentUser.user_id}`) || "{}");

      // Normalize older board names
      Object.keys(boards).forEach(k => {
        if (boards[k] === "Weekend Curation") boards[k] = "Weekend Watch";
        if (boards[k] === "Permanent Library") boards[k] = "Favorites";
      });

      let items = [...watchlistCache];

      // 1. Text Search Filter
      if (watchlistSearchQuery) {
        const q = watchlistSearchQuery.toLowerCase();
        items = items.filter(m => {
          const t = (m.title || "").toLowerCase();
          const o = (m.overview || "").toLowerCase();
          const g = (m.genres || []).join(" ").toLowerCase();
          return t.includes(q) || o.includes(q) || g.includes(q);
        });
      }

      // 2. Format Filter
      if (watchlistFormatFilter !== "all") {
        items = items.filter(m => {
          const tag = getFormatTag(m).toLowerCase();
          if (watchlistFormatFilter === "movie") return tag === "film";
          if (watchlistFormatFilter === "series") return tag === "series";
          if (watchlistFormatFilter === "anime") return tag === "anime";
          if (watchlistFormatFilter === "kdrama") return tag === "k-drama" || tag === "kdrama";
          return true;
        });
      }

      // 3. Board Filter
      if (selectedWatchlistBoard !== "ALL") {
        items = items.filter(m => {
          const b = boards[m.tmdb_id] || "Watch Tonight";
          return b === selectedWatchlistBoard;
        });
      }

      // 4. Sort Items
      items.sort((a, b) => {
        let diff = 0;
        if (watchlistSortBy === "rating") {
          diff = (Number(b.vote_average) || 0) - (Number(a.vote_average) || 0);
        } else if (watchlistSortBy === "title") {
          diff = (a.title || "").localeCompare(b.title || "");
        } else if (watchlistSortBy === "year") {
          diff = (b.release_date || "").localeCompare(a.release_date || "");
        } else {
          // recent (saved_at)
          diff = (b.saved_at || "").localeCompare(a.saved_at || "");
        }
        return (watchlistSortOrder === "asc") ? -diff : diff;
      });

      // Update counter and reset button
      const statsEl = document.getElementById("watchlistStatsCount");
      if (statsEl) {
        const total = watchlistCache.length;
        if (items.length === total) {
          statsEl.textContent = `Showing all ${total} saved title${total === 1 ? '' : 's'}`;
        } else {
          statsEl.textContent = `Showing ${items.length} of ${total} saved titles`;
        }
      }

      const isFiltered = (selectedWatchlistBoard !== "ALL") || (watchlistFormatFilter !== "all") || Boolean(watchlistSearchQuery) || (watchlistSortBy !== "recent") || (watchlistSortOrder !== "desc");
      const resetBtn = document.getElementById("watchlistResetBtn");
      if (resetBtn) resetBtn.classList.toggle("hidden", !isFiltered);

      const grid = document.getElementById("watchlistGrid");
      if (!items.length) {
        if (!watchlistCache.length) {
          grid.innerHTML = `
            <div style="grid-column: 1 / -1; text-align:center; padding:50px 20px; background:var(--surface); border:1px solid var(--border); border-radius:var(--r-xl);">
              <h3 style="font-size:1.15rem; color:#fff; margin-bottom:6px;">Your Watchlist is Empty</h3>
              <p style="font-size:0.84rem; color:var(--text-muted); margin-bottom:16px;">Save movies or shows from CineBuddy, the Match Deck, or Explore to see them here.</p>
              <button class="btn-primary" onclick="switchPage('concierge')">Find What to Watch</button>
            </div>
          `;
        } else {
          grid.innerHTML = `
            <div style="grid-column: 1 / -1; text-align:center; padding:50px 20px; background:var(--surface); border:1px solid var(--border); border-radius:var(--r-xl);">
              <h3 style="font-size:1.15rem; color:#fff; margin-bottom:6px;">No Titles Match Your Filter</h3>
              <p style="font-size:0.84rem; color:var(--text-muted); margin-bottom:16px;">Try clearing your search or switching to "All Lists".</p>
              <button class="btn-secondary" onclick="resetWatchlistFilters()">Clear All Filters</button>
            </div>
          `;
        }
        return;
      }

      grid.innerHTML = items.map(m => {
        movieStore.set(m.tmdb_id, m);
        const rel = getReleaseInfo(m);
        const poster = m.poster_path ? `${TMDB_IMG}${m.poster_path}` : "";
        const year = rel.year;
        const curBoard = boards[m.tmdb_id] || "Watch Tonight";
        const langCode = (m.original_language || "en").toUpperCase();

        return `
          <div class="movie-card" style="cursor:default;">
            <div class="movie-poster-wrap" onclick="openMovieDrawer(${m.tmdb_id})" style="cursor:pointer;">
              <img class="movie-poster" src="${poster}" alt="${escapeHtml(m.title)}" />
              <div class="rating-badge">${starIcon(11)}${Number(m.vote_average || 0).toFixed(1)}</div>
              <div class="lang-badge">${langCode}</div>
              <div class="format-badge">${getFormatTag(m)}</div>
              ${!rel.isReleased ? `<div class="upcoming-badge">Upcoming</div>` : ''}
            </div>
            <div class="movie-card-info">
              <div class="movie-card-title" onclick="openMovieDrawer(${m.tmdb_id})" style="cursor:pointer;" title="${escapeHtml(m.title)}">${escapeHtml(m.title)}</div>
              <div class="movie-card-sub" style="margin-bottom:8px;">${!rel.isReleased ? `<span style="color:#fbbf24; font-weight:700;">Upcoming</span> · ` : ''}${year} · ${getGenreDisplay(m.genres, 2)}</div>
              <div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">
                <select style="font-size:0.75rem; padding:4px 6px; background:var(--surface-3); border-color:var(--border);" onchange="updateMovieBoard(${m.tmdb_id}, this.value)">
                  <option value="Watch Tonight" ${curBoard === 'Watch Tonight' ? 'selected' : ''}>Watch Tonight</option>
                  <option value="Weekend Watch" ${curBoard === 'Weekend Watch' ? 'selected' : ''}>Weekend Watch</option>
                  <option value="Favorites" ${curBoard === 'Favorites' ? 'selected' : ''}>Favorites</option>
                </select>
                <button class="btn-icon" style="width:28px; height:28px;" onclick="removeFromWatchlist(${m.tmdb_id})" title="Remove from watchlist">
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                </button>
              </div>
            </div>
          </div>
        `;
      }).join("");
    }

    function updateMovieBoard(tmdbId, boardName) {
      if (!currentUser || currentUser.is_demo) return;
      const key = `nextmovie_boards_${currentUser.user_id}`;
      const boards = JSON.parse(localStorage.getItem(key) || "{}");
      boards[tmdbId] = boardName;
      localStorage.setItem(key, JSON.stringify(boards));
      showToast(`Moved to "${boardName}"`, "success");
      renderWatchlist();
    }

    async function saveToWatchlist(tmdbId) {
      if (!currentUser || currentUser.is_demo) {
        showToast("Demo Preview: Create an account to save films to your Watchlist.", "info");
        return;
      }
      try {
        const res = await authFetch(`${API_BASE}/deck/swipe`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: currentUser.user_id,
            tmdb_id: tmdbId,
            action: "watchlist",
          }),
        });
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(errData.detail || "Failed to save to Watchlist");
        }
        userActions.set(tmdbId, "watchlist");
        showToast("Saved to your Watchlist", "success");
        const wlPage = document.getElementById("pageWatchlist");
        if (wlPage && !wlPage.classList.contains("hidden")) {
          loadWatchlist();
        }
      } catch (err) {
        showToast("Error saving to watchlist: " + err.message, "error");
      }
    }

    async function removeFromWatchlist(tmdbId) {
      if (!currentUser || currentUser.is_demo) return;
      try {
        const res = await authFetch(`${API_BASE}/users/${currentUser.user_id}/interactions/${tmdbId}`, {
          method: "DELETE",
        });
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(errData.detail || "Failed to remove item");
        }
        watchlistCache = watchlistCache.filter(m => m.tmdb_id !== tmdbId);
        renderWatchlist();
        showToast("Removed from library", "info");
      } catch (err) {
        showToast("Error removing item: " + err.message, "error");
      }
    }

    /* =====================================================
       8. MOVIE DETAILS DRAWER
    ===================================================== */
    async function openMovieDrawer(tmdbId) {
      const panel = document.getElementById("drawerPanel");
      document.getElementById("movieDrawer").classList.remove("hidden");
      panel.innerHTML = `<div style="color:var(--text-muted); padding:30px; text-align:center;">Loading movie details…</div>`;

      try {
        const res = await fetch(`${API_BASE}/movies/details/${tmdbId}`);
        const m = await res.json();
        if (!res.ok) {
          throw new Error(m.detail || `Failed to load details (HTTP ${res.status})`);
        }
        movieStore.set(tmdbId, m);
        renderDrawerContent(m);
      } catch (err) {
        panel.innerHTML = `<div style="color:var(--accent); padding:30px;">Error loading details: ${escapeHtml(err.message)}</div>`;
      }
    }

    function renderDrawerContent(m) {
      const panel = document.getElementById("drawerPanel");
      const rel = getReleaseInfo(m);
      const poster = m.poster_path ? `${TMDB_IMG}${m.poster_path}` : "";
      const backdrop = m.backdrop_path ? `${TMDB_BACKDROP}${m.backdrop_path}` : "";
      const year = rel.year;
      const rating = Number(m.vote_average || 0).toFixed(1);
      const langUpper = (m.original_language || "en").toUpperCase();
      const ytSearchUrl = `https://www.youtube.com/results?search_query=${encodeURIComponent(m.title + ' ' + year + ' official trailer')}`;

      // Movie Genres
      const allGenres = formatGenres(m.genres);
      const genreDisplayStr = allGenres.length ? allGenres.join(", ") : "Cinema";
      const genreBadgesHtml = allGenres.map(g => `<span class="iso-chip" style="background:rgba(255,255,255,0.06); color:#fff; border-color:rgba(255,255,255,0.18); font-size:0.75rem; padding:4px 10px; font-weight:600;">${escapeHtml(g)}</span>`).join("");

      // Where to Watch / OTT Providers
      const ottList = m.watch_providers || [];
      const ottSearchUrl = `https://www.google.com/search?q=${encodeURIComponent('where to watch ' + m.title + ' ' + year + ' streaming')}`;

      panel.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <span class="why-chip">${langUpper} · ${getFormatTag(m)}</span>
          <button class="btn-icon" onclick="closeDrawer()">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>

        <!-- Dedicated Release Status Banner -->
        <div class="drawer-release-box ${rel.isReleased ? 'box-released' : 'box-upcoming'}">
          <span class="status-indicator-dot ${rel.isReleased ? 'dot-released' : 'dot-upcoming'}"></span>
          <div>
            <span style="font-size:0.75rem; font-weight:800; text-transform:uppercase; letter-spacing:0.08em; color:${rel.isReleased ? '#34d399' : '#fbbf24'};">
              ${rel.badge}
            </span>
            <span style="font-size:0.82rem; color:rgba(255,255,255,0.85); font-weight:600; margin-left:6px;">
              — ${escapeHtml(rel.dateLabel)}
            </span>
          </div>
        </div>

        <div style="position:relative; border-radius:var(--r-md); overflow:hidden; aspect-ratio:16/9; background:#000;">
          <img src="${backdrop || poster}" style="width:100%; height:100%; object-fit:cover; display:block;" />
          <div style="position:absolute; inset:0; background:linear-gradient(180deg, transparent 40%, rgba(18,20,28,0.95) 100%);"></div>
          <div style="position:absolute; bottom:14px; left:16px; right:16px;">
            <h2 style="font-size:1.45rem; color:#fff; line-height:1.2;">${escapeHtml(m.title)}</h2>
            <div style="font-size:0.8rem; color:var(--text-muted); margin-top:3px;">
              <span>${rel.isReleased ? year : `<strong style="color:#fbbf24;">${rel.badge}</strong> (${year})`}</span> · <span style="color:var(--gold); font-weight:700; display:inline-flex; align-items:center;">${starIcon(11)}${rating}</span> · <span>${escapeHtml(genreDisplayStr)}</span>
            </div>
          </div>
        </div>

        <!-- Dedicated Genre Tags Bar -->
        ${genreBadgesHtml ? `
          <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:2px;">
            ${genreBadgesHtml}
          </div>
        ` : ''}

        <div style="display:flex; gap:10px;">
          <button class="btn-primary" style="flex:1; justify-content:center;" onclick="saveToWatchlist(${m.tmdb_id})">
            Save to Watchlist
          </button>
        </div>

        <!-- Where to Watch (OTT Providers) -->
        <div style="background:var(--surface-2); border:1px solid var(--border); border-radius:var(--r-md); padding:12px 14px;">
          <div style="font-size:0.72rem; font-weight:800; color:var(--text-sub); text-transform:uppercase; letter-spacing:0.08em; margin-bottom:8px; display:flex; align-items:center; gap:6px;">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><rect x="2" y="7" width="20" height="15" rx="2" ry="2"/><polyline points="17 2 12 7 7 2"/></svg>
            Where to Watch (Streaming &amp; OTT)
          </div>
          ${ottList.length ? `
            <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
              ${ottList.map(p => `
                <span class="pill selected" style="font-size:0.76rem; padding:4px 10px; cursor:default;">
                  ${escapeHtml(p)}
                </span>
              `).join('')}
              ${m.watch_link ? `
                <a href="${escapeHtml(m.watch_link)}" target="_blank" rel="noopener" style="font-size:0.75rem; color:var(--gold); font-weight:700; text-decoration:none; margin-left:6px;">
                  Stream Now ↗
                </a>
              ` : ''}
            </div>
          ` : `
            <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">
              <span style="font-size:0.8rem; color:var(--text-muted);">Platform listings updating.</span>
              <a href="${ottSearchUrl}" target="_blank" rel="noopener" class="pill" style="font-size:0.76rem; color:var(--text); text-decoration:none; display:inline-flex; align-items:center; gap:4px;">
                <span>Check OTT on Google ↗</span>
              </a>
            </div>
          `}
        </div>

        <div>
          <h4 style="font-size:0.75rem; font-weight:800; color:var(--text-sub); text-transform:uppercase; letter-spacing:0.1em; margin-bottom:6px;">Story Summary</h4>
          <p style="font-size:0.86rem; color:var(--text); line-height:1.6;">${escapeHtml(m.overview || 'Synopsis not available.')}</p>
        </div>

        <div>
          <h4 style="font-size:0.75rem; font-weight:800; color:var(--text-sub); text-transform:uppercase; letter-spacing:0.1em; margin-bottom:4px;">Release Status &amp; Date</h4>
          <div style="font-size:0.88rem; color:#fff; font-weight:600;">
            <span style="color:${rel.isReleased ? '#34d399' : '#fbbf24'}; font-weight:700;">${rel.badge}</span> · ${escapeHtml(rel.dateLabel)}
          </div>
        </div>

        <div>
          <h4 style="font-size:0.75rem; font-weight:800; color:var(--text-sub); text-transform:uppercase; letter-spacing:0.1em; margin-bottom:4px;">Genres</h4>
          <div style="font-size:0.88rem; color:#fff; font-weight:600;">${escapeHtml(genreDisplayStr)}</div>
        </div>

        ${m.director ? `
          <div>
            <h4 style="font-size:0.75rem; font-weight:800; color:var(--text-sub); text-transform:uppercase; letter-spacing:0.1em; margin-bottom:4px;">Director / Creator</h4>
            <div style="font-size:0.88rem; color:#fff; font-weight:600;">${escapeHtml(m.director)}</div>
          </div>
        ` : ''}

        ${m.cast && m.cast.length ? `
          <div>
            <h4 style="font-size:0.75rem; font-weight:800; color:var(--text-sub); text-transform:uppercase; letter-spacing:0.1em; margin-bottom:4px;">Cast &amp; Actors</h4>
            <div style="font-size:0.86rem; color:var(--text-muted);">${m.cast.map(escapeHtml).join(' · ')}</div>
          </div>
        ` : ''}

        <!-- Official Movie Trailer -->
        <div>
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <h4 style="font-size:0.75rem; font-weight:800; color:var(--text-sub); text-transform:uppercase; letter-spacing:0.1em;">Official Trailer</h4>
            <a href="${ytSearchUrl}" target="_blank" rel="noopener" style="font-size:0.75rem; color:var(--text-muted); text-decoration:none;">Open in YouTube ↗</a>
          </div>
          ${m.trailer_key ? `
            <div style="aspect-ratio:16/9; border-radius:var(--r-md); overflow:hidden; border:1px solid var(--border); background:#000;">
              <iframe width="100%" height="100%" src="https://www.youtube.com/embed/${m.trailer_key}" title="Official Trailer" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>
            </div>
          ` : `
            <div style="background:var(--surface-2); border:1px dashed var(--border); border-radius:var(--r-md); padding:20px; text-align:center;">
              <p style="font-size:0.82rem; color:var(--text-muted); margin-bottom:12px;">Original YouTube trailer is available to watch directly.</p>
              <a href="${ytSearchUrl}" target="_blank" rel="noopener" class="btn-secondary" style="display:inline-flex; align-items:center; gap:8px; font-size:0.82rem; text-decoration:none; padding:8px 16px;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                <span>Watch Official Trailer on YouTube ↗</span>
              </a>
            </div>
          `}
        </div>
      `;
    }

    function closeDrawer() {
      document.getElementById("movieDrawer").classList.add("hidden");
    }

    /* ===== UTILITIES ===== */
    function escapeHtml(t) {
      if (!t) return "";
      return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function renderMarkdown(text) {
      return text
        .replace(/^### (.*$)/gim, '<h3 style="margin-bottom:6px; color:#fff;">$1</h3>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/^(?:&gt;|>)\s*(.*$)/gim, '<blockquote style="border-left:3px solid var(--accent); padding-left:10px; margin:6px 0; color:var(--text-muted);">$1</blockquote>')
        .replace(/\n\n/g, '<br><br>')
        .replace(/\n/g, '<br>');
    }

    /* =====================================================
       INITIALIZATION GATE
    ===================================================== */
    setupDeckHotkeys();
    const saved = localStorage.getItem("nextmovie_user");
    if (saved) {
      try {
        currentUser = JSON.parse(saved);
        routeUserGate();
      } catch {
        showTopView("authView");
      }
    } else {
      showTopView("authView");
    }
