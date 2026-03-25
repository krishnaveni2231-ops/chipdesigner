/**
 * ChipDesign — Local Database Mock
 * 
 * Provides a localStorage-backed Supabase client substitute.
 * All design data is stored locally in the browser.
 */

(function () {
    // ── Fake User ──────────────────────────────────────────────
    const FAKE_USER = { id: "local-user-001", email: "user@chipdesign.app", role: "authenticated" };
    const FAKE_SESSION = { user: FAKE_USER, access_token: "fake-local-token", expires_at: 9999999999 };

    // ── LocalStorage helpers ───────────────────────────────────
    function lsGet(key) {
        try { return JSON.parse(localStorage.getItem(key) || "null"); }
        catch { return null; }
    }
    function lsSet(key, val) {
        localStorage.setItem(key, JSON.stringify(val));
    }
    function getTable(name) { return lsGet("__db_" + name) || []; }
    function setTable(name, rows) { lsSet("__db_" + name, rows); }

    // ── Ensure profiles table has our user ─────────────────────
    const profiles = getTable("profiles");
    if (!profiles.find(p => p.id === FAKE_USER.id)) {
        profiles.push({ id: FAKE_USER.id, email: FAKE_USER.email, approved: true });
        setTable("profiles", profiles);
    }

    // ── Build chainable query API ──────────────────────────────
    function buildQueryChain(table) {
        const ctx = { filters: [], orderCol: null, ascending: true };

        function applyFilters(rows) {
            let result = rows;
            ctx.filters.forEach(f => {
                result = result.filter(r => r[f.col] === f.val);
            });
            if (ctx.orderCol) {
                result.sort((a, b) => {
                    if (a[ctx.orderCol] < b[ctx.orderCol]) return ctx.ascending ? -1 : 1;
                    if (a[ctx.orderCol] > b[ctx.orderCol]) return ctx.ascending ? 1 : -1;
                    return 0;
                });
            }
            return result;
        }

        const chain = {
            select: function (cols) { return chain; },
            eq: function (col, val) { ctx.filters.push({ col, val }); return chain; },
            order: function (col, opts) { ctx.orderCol = col; ctx.ascending = opts?.ascending ?? true; return chain; },
            single: function () {
                const rows = getTable(table);
                const filtered = applyFilters(rows);
                const match = filtered[0] || null;
                return Promise.resolve({ data: match, error: match ? null : { message: "Not found", code: "PGRST116" } });
            },
            // Make the chain thenable (for await without .single())
            then: function (resolve, reject) {
                const rows = getTable(table);
                const filtered = applyFilters(rows);
                return Promise.resolve({ data: filtered, error: null }).then(resolve, reject);
            },

            insert: function (row) {
                const newRow = {
                    ...row,
                    id: row.id || crypto.randomUUID(),
                    created_at: row.created_at || new Date().toISOString(),
                    updated_at: new Date().toISOString()
                };
                const rows = getTable(table);
                rows.push(newRow);
                setTable(table, rows);

                return {
                    select: function () {
                        return {
                            single: function () {
                                return Promise.resolve({ data: newRow, error: null });
                            },
                            then: function (resolve, reject) {
                                return Promise.resolve({ data: [newRow], error: null }).then(resolve, reject);
                            }
                        };
                    },
                    then: function (resolve, reject) {
                        return Promise.resolve({ data: newRow, error: null }).then(resolve, reject);
                    }
                };
            },

            upsert: function (row) {
                const rows = getTable(table);
                const idx = rows.findIndex(r => r.id === row.id);
                const updatedRow = { ...row, updated_at: new Date().toISOString() };
                if (idx >= 0) {
                    rows[idx] = { ...rows[idx], ...updatedRow };
                } else {
                    updatedRow.created_at = updatedRow.created_at || new Date().toISOString();
                    rows.push(updatedRow);
                }
                setTable(table, rows);
                return Promise.resolve({ data: updatedRow, error: null });
            },

            delete: function () {
                return {
                    eq: function (col, val) {
                        let rows = getTable(table);
                        rows = rows.filter(r => r[col] !== val);
                        setTable(table, rows);
                        return Promise.resolve({ error: null });
                    }
                };
            }
        };
        return chain;
    }

    // ── Monkey-patch: wait for `rt` to exist, then override ────
    // We use Object.defineProperty to intercept when main.js sets the global
    let _intercepted = false;

    // Override the Supabase createClient to return our mock
    const origFetch = window.fetch;
    window.fetch = function (url, opts) {
        // Block any calls to supabase
        if (typeof url === "string" && url.includes("supabase.co")) {
            // blocked
            // Return a fake successful response
            return Promise.resolve(new Response(JSON.stringify({ data: null }), {
                status: 200,
                headers: { "Content-Type": "application/json" }
            }));
        }
        return origFetch.apply(this, arguments);
    };

    // The mock Supabase client
    window.__FAKE_SUPABASE = {
        auth: {
            getUser: function () { return Promise.resolve({ data: { user: FAKE_USER }, error: null }); },
            getSession: function () { return Promise.resolve({ data: { session: FAKE_SESSION }, error: null }); },
            onAuthStateChange: function (cb) {
                setTimeout(function () { cb("SIGNED_IN", FAKE_SESSION); }, 0);
                return { data: { subscription: { unsubscribe: function () { } } } };
            },
            signOut: function () { return Promise.resolve({ error: null }); }
        },
        channel: function () {
            return { on: function () { return this; }, subscribe: function () { return {}; } };
        },
        removeChannel: function () { },
        from: function (table) { return buildQueryChain(table); }
    };

    // ready
})();
