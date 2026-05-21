/**
 * UMKM Scraper — Frontend Application Logic
 * Handles form submission, SSE progress, table rendering, downloads,
 * and orchestrated entrance animations.
 */

// ===== State =====
let currentSessionId = null;
let eventSource = null;
let allResults = [];

// ===== DOM Elements =====
const form = document.getElementById("scrapeForm");
const btnSubmit = document.getElementById("btnSubmit");
const btnText = document.getElementById("btnText");
const btnSpinner = document.getElementById("btnSpinner");

const progressSection = document.getElementById("progressSection");
const progressBar = document.getElementById("progressBar");
const progressMessage = document.getElementById("progressMessage");
const progressPercent = document.getElementById("progressPercent");
const progressSpinner = document.getElementById("progressSpinner");

const resultsSection = document.getElementById("resultsSection");
const resultsBody = document.getElementById("resultsBody");
const downloadSection = document.getElementById("downloadSection");
const btnDownload = document.getElementById("btnDownload");

const statTotal = document.getElementById("statTotal");
const statPhone = document.getElementById("statPhone");
const statInstagram = document.getElementById("statInstagram");
const statRating = document.getElementById("statRating");

const historyList = document.getElementById("historyList");

const toastContainer = document.getElementById("toastContainer");

// ===== Init =====
document.addEventListener("DOMContentLoaded", () => {
    loadHistory();
    initEntranceAnimations();
});

// ===== Entrance Animations =====
function initEntranceAnimations() {
    const staggerEls = document.querySelectorAll(".stagger-in");

    // Use IntersectionObserver for scroll-triggered reveals
    const observer = new IntersectionObserver(
        (entries) => {
            entries.forEach((entry, i) => {
                if (entry.isIntersecting) {
                    // Stagger delay based on element index in current batch
                    const delay = i * 120;
                    setTimeout(() => {
                        entry.target.classList.add("visible");
                    }, delay);
                    observer.unobserve(entry.target);
                }
            });
        },
        { threshold: 0.1, rootMargin: "0px 0px -40px 0px" }
    );

    staggerEls.forEach((el, idx) => {
        // Set initial stagger delay via CSS custom property
        el.style.transitionDelay = `${idx * 100 + 400}ms`;
        observer.observe(el);
    });

    // Trigger above-fold elements immediately
    requestAnimationFrame(() => {
        staggerEls.forEach((el) => {
            const rect = el.getBoundingClientRect();
            if (rect.top < window.innerHeight) {
                el.classList.add("visible");
            }
        });
    });
}

// ===== Form Submit =====
form.addEventListener("submit", async (e) => {
    e.preventDefault();

    const keyword = document.getElementById("keyword").value.trim();
    const city = document.getElementById("city").value.trim();
    const maxResults = parseInt(document.getElementById("maxResults").value) || 20;
    const searchInstagram = document.getElementById("searchInstagram").checked;

    if (!keyword || !city) {
        showToast("Harap isi keyword dan kota.", "error");
        return;
    }

    // Reset state
    allResults = [];
    resultsBody.innerHTML = "";
    updateStats();

    // UI: loading state
    setLoading(true);
    showProgress();
    hideDownload();

    try {
        const response = await fetch("/api/scrape", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                keyword,
                city,
                max_results: maxResults,
                search_instagram: searchInstagram,
            }),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Gagal memulai scraping.");
        }

        currentSessionId = data.session_id;
        showToast("Scraping dimulai! Mohon tunggu...", "info");

        // Start SSE
        connectSSE(currentSessionId);

    } catch (err) {
        showToast(err.message, "error");
        setLoading(false);
        hideProgress();
    }
});

// ===== SSE Connection =====
function connectSSE(sessionId) {
    if (eventSource) {
        eventSource.close();
    }

    eventSource = new EventSource(`/api/progress/${sessionId}`);

    eventSource.onmessage = (event) => {
        const data = JSON.parse(event.data);

        if (data.keepalive) return;

        // Update progress UI
        updateProgress(data.percent, data.message);

        // New result item
        if (data.new_item) {
            addResultRow(data.new_item);
            updateStats();
        }

        // Final results
        if (data.results && Array.isArray(data.results)) {
            // Replace all results with final data
            allResults = data.results;
            renderAllResults();
            updateStats();
        }

        // Check completion
        if (data.status === "completed") {
            completeSession(data);
        } else if (data.status === "error") {
            errorSession(data);
        }
    };

    eventSource.onerror = () => {
        eventSource.close();
        // Don't show error if already completed
        if (progressBar.style.width !== "100%") {
            showToast("Koneksi terputus. Coba lagi.", "error");
            setLoading(false);
        }
    };
}

// ===== Progress UI =====
function showProgress() {
    progressSection.classList.add("active");
    resultsSection.style.display = "block";

    // Animate stats in
    const statsStagger = resultsSection.querySelectorAll(".stagger-in");
    statsStagger.forEach((el, i) => {
        el.style.transitionDelay = `${i * 80}ms`;
        requestAnimationFrame(() => el.classList.add("visible"));
    });
}

function hideProgress() {
    progressSection.classList.remove("active");
}

function updateProgress(percent, message) {
    progressBar.style.width = `${Math.max(0, Math.min(100, percent))}%`;
    progressMessage.textContent = message || "";
    progressPercent.textContent = `${percent}%`;
}

function setLoading(loading) {
    btnSubmit.disabled = loading;
    btnSpinner.style.display = loading ? "inline-block" : "none";
    btnText.textContent = loading ? "Scraping..." : "⚡ Mulai Scraping";
    progressSpinner.style.display = loading ? "inline-block" : "none";
}

function showDownload(filename) {
    downloadSection.classList.add("active");
    btnDownload.onclick = () => {
        window.location.href = `/api/download/${filename}`;
    };
}

function hideDownload() {
    downloadSection.classList.remove("active");
}

function completeSession(data) {
    eventSource.close();
    setLoading(false);
    updateProgress(100, data.message || "Selesai!");
    progressSpinner.style.display = "none";

    if (data.filename) {
        showDownload(data.filename);
    }

    showToast(`Berhasil! ${data.total_results || allResults.length} data ditemukan.`, "success");
    loadHistory();
}

function errorSession(data) {
    eventSource.close();
    setLoading(false);
    progressSpinner.style.display = "none";
    showToast(data.error || "Terjadi error.", "error");
}

// ===== Results Table =====
function addResultRow(item) {
    // Check if item already exists
    const exists = allResults.find(r => r.nama === item.nama);
    if (exists) return;

    allResults.push(item);
    const row = createRow(item, allResults.length);
    resultsBody.appendChild(row);
}

function renderAllResults() {
    resultsBody.innerHTML = "";
    allResults.forEach((item, idx) => {
        item.no = idx + 1;
        const row = createRow(item, idx + 1);
        resultsBody.appendChild(row);
    });
}

function createRow(item, index) {
    const tr = document.createElement("tr");
    tr.className = "new-row";

    const phone = item.telepon || "";
    const instagram = item.instagram || "";
    const rating = item.rating || "";
    const address = item.alamat || "";
    const website = item.website || "";

    tr.innerHTML = `
        <td class="cell-center">${index}</td>
        <td class="cell-name">${escapeHtml(item.nama || "-")}</td>
        <td>${escapeHtml(item.kategori || "") || '<span class="empty-cell">—</span>'}</td>
        <td class="cell-address">${escapeHtml(address) || '<span class="empty-cell">—</span>'}</td>
        <td class="cell-phone">${phone ? escapeHtml(phone) : '<span class="empty-cell">—</span>'}</td>
        <td class="cell-instagram">${instagram ? escapeHtml(instagram) : '<span class="empty-cell">—</span>'}</td>
        <td>${rating ? `<span class="cell-rating">★ ${escapeHtml(rating)}</span>` : '<span class="empty-cell">—</span>'}</td>
    `;

    return tr;
}

// ===== Stats =====
function updateStats() {
    const total = allResults.length;
    const withPhone = allResults.filter(r => r.telepon).length;
    const withIg = allResults.filter(r => r.instagram).length;
    const avgRating = total > 0
        ? (allResults.reduce((sum, r) => sum + (parseFloat(r.rating) || 0), 0) / total).toFixed(1)
        : "0";

    animateCounter(statTotal, total);
    animateCounter(statPhone, withPhone);
    animateCounter(statInstagram, withIg);
    statRating.textContent = avgRating;
}

function animateCounter(el, target) {
    const current = parseInt(el.textContent) || 0;
    if (current === target) return;

    const duration = 400;
    const startTime = performance.now();

    function tick(now) {
        const elapsed = now - startTime;
        const progress = Math.min(elapsed / duration, 1);
        // Ease out quad
        const eased = 1 - (1 - progress) * (1 - progress);
        const value = Math.round(current + (target - current) * eased);
        el.textContent = value;
        if (progress < 1) requestAnimationFrame(tick);
    }

    requestAnimationFrame(tick);
}

// ===== History =====
async function loadHistory() {
    try {
        const response = await fetch("/api/history");
        const files = await response.json();

        if (files.length === 0) {
            historyList.innerHTML = `
                <div class="empty-state">
                    <div class="empty-state-icon">▢</div>
                    <div class="empty-state-text">Belum ada riwayat scraping</div>
                </div>
            `;
            return;
        }

        historyList.innerHTML = files.map(f => `
            <div class="history-item">
                <div class="history-info">
                    <div class="history-filename">◇ ${escapeHtml(f.filename)}</div>
                    <div class="history-meta">${f.size} · ${f.created}</div>
                </div>
                <button class="btn btn-secondary btn-sm" onclick="downloadFile('${escapeHtml(f.filename)}')">
                    ↓ Download
                </button>
            </div>
        `).join("");

    } catch {
        historyList.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-text">Gagal memuat riwayat</div>
            </div>
        `;
    }
}

function downloadFile(filename) {
    window.location.href = `/api/download/${filename}`;
}

// ===== Toast =====
function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;

    const icons = { success: "✓", error: "✗", info: "◆" };
    toast.innerHTML = `<span style="font-weight:700">${icons[type] || "◆"}</span> ${escapeHtml(message)}`;

    toastContainer.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 3500);
}

// ===== Utilities =====
function escapeHtml(text) {
    if (!text) return "";
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}
