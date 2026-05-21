"""
Google Maps Scraper Module
Menggunakan Playwright untuk scraping data bisnis dari Google Maps.
"""

import asyncio
import random
import re
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout


class GoogleMapsScraper:
    """Scraper untuk mengambil data bisnis dari Google Maps."""

    def __init__(self, progress_callback=None):
        """
        Args:
            progress_callback: Fungsi callback untuk mengirim update progress.
                               Signature: callback(message: str, percent: int, data: dict|None)
        """
        self.progress_callback = progress_callback
        self.browser = None
        self.page = None
        self.playwright = None

    def _emit(self, message, percent=0, data=None):
        """Kirim progress update."""
        if self.progress_callback:
            self.progress_callback(message, percent, data)

    async def start_browser(self):
        """Inisialisasi browser Playwright."""
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ]
        )
        context = await self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            locale="id-ID",
            timezone_id="Asia/Jakarta",
        )
        # Tambahkan cookies untuk bypass Google consent screen
        await context.add_cookies([
            {
                "name": "CONSENT",
                "value": "YES+cb.20230501-07-p0.id+FX+999",
                "domain": ".google.com",
                "path": "/"
            },
            {
                "name": "CONSENT",
                "value": "YES+cb.20230501-07-p0.id+FX+999",
                "domain": ".google.co.id",
                "path": "/"
            }
        ])
        self.page = await context.new_page()

    async def close_browser(self):
        """Tutup browser."""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def search(self, keyword, city, max_results=30):
        """
        Cari bisnis di Google Maps.

        Args:
            keyword: Jenis usaha (misal: "warung makan")
            city: Nama kota (misal: "Bandung")
            max_results: Jumlah maksimal hasil

        Returns:
            List of dict berisi data bisnis
        """
        results = []
        query = f"{keyword} di {city}"

        try:
            await self.start_browser()
            self._emit(f"Membuka Google Maps...", 5)

            # Navigate to Google Maps
            await self.page.goto(
                "https://www.google.com/maps",
                wait_until="domcontentloaded",
                timeout=30000
            )
            await self._random_delay(1, 2)

            # Accept cookies/consent if shown
            try:
                consent_selectors = [
                    "button:has-text('Terima semua')",
                    "button:has-text('Saya setuju')",
                    "button:has-text('Setuju')",
                    "button:has-text('Accept all')",
                    "button:has-text('Accept')",
                    "button:has-text('I agree')",
                    "button:has-text('Agree')",
                    "form[action*='consent'] button",
                    "form button:has-text('Terima')",
                    "form button:has-text('Accept')"
                ]
                for selector in consent_selectors:
                    try:
                        btn = self.page.locator(selector)
                        if await btn.count() > 0:
                            await btn.first.wait_for(state="visible", timeout=2000)
                            await btn.first.click()
                            self._emit("Consent disetujui...", 7)
                            await self._random_delay(1, 2)
                            break
                    except Exception:
                        pass
            except Exception:
                pass

            # Type search query
            self._emit(f'Mencari "{query}"...', 10)
            
            # Find search box with robust selector options
            search_box = None
            search_box_selectors = [
                "#searchboxinput",
                "input#searchboxinput",
                "textarea#searchboxinput",
                "input[name='q']",
                "textarea[name='q']",
                "input[jsaction*='search']",
                "input[aria-label*='Search']",
                "input[aria-label*='Cari']"
            ]
            
            for sel in search_box_selectors:
                try:
                    locator = self.page.locator(sel)
                    if await locator.count() > 0 and await locator.first.is_visible():
                        search_box = locator.first
                        break
                except Exception:
                    pass
            
            if not search_box:
                search_box = self.page.locator("#searchboxinput")
                await search_box.wait_for(state="visible", timeout=15000)

            await search_box.click()
            await self._random_delay(0.3, 0.6)

            # Type like a human
            await search_box.fill("")
            for char in query:
                await search_box.type(char, delay=random.randint(30, 80))
            await self._random_delay(0.3, 0.5)

            # Press Enter to search
            await self.page.keyboard.press("Enter")
            await self._random_delay(3, 5)

            self._emit("Memuat hasil pencarian...", 15)

            # Wait for results feed
            try:
                await self.page.wait_for_selector(
                    'div[role="feed"]',
                    timeout=15000
                )
            except PlaywrightTimeout:
                # Mungkin hanya 1 hasil (langsung ke detail)
                single = await self._extract_single_result()
                if single:
                    results.append(single)
                    self._emit("Ditemukan 1 hasil.", 90, single)
                    return results
                self._emit("Tidak ditemukan hasil.", 100)
                return results

            # Scroll and collect results
            results = await self._scroll_and_collect(max_results)
            return results

        except Exception as e:
            self._emit(f"Error: {str(e)}", -1)
            raise
        finally:
            await self.close_browser()

    async def _scroll_and_collect(self, max_results):
        """Scroll result feed dan kumpulkan data bisnis."""
        results = []
        seen_names = set()
        scroll_count = 0
        max_scroll = 30  # Max scroll attempts
        no_new_count = 0

        feed = self.page.locator('div[role="feed"]')

        while len(results) < max_results and scroll_count < max_scroll:
            scroll_count += 1

            # Get all listing links in the feed
            listings = self.page.locator('div[role="feed"] > div > div > a[href*="/maps/place/"]')
            count = await listings.count()

            self._emit(
                f"Scrolling... ({len(results)}/{max_results} data ditemukan)",
                15 + int((len(results) / max_results) * 55)
            )

            new_found = False
            for i in range(count):
                if len(results) >= max_results:
                    break

                try:
                    listing = listings.nth(i)
                    aria_label = await listing.get_attribute("aria-label")

                    if not aria_label or aria_label in seen_names:
                        continue

                    seen_names.add(aria_label)
                    new_found = True

                    # Klik listing untuk detail
                    detail = await self._get_listing_detail(listing, aria_label)
                    if detail:
                        detail["no"] = len(results) + 1
                        results.append(detail)
                        self._emit(
                            f'Data #{len(results)}: {detail["nama"]}',
                            15 + int((len(results) / max_results) * 55),
                            detail
                        )

                    await self._random_delay(0.5, 1.5)

                except Exception as e:
                    continue

            if not new_found:
                no_new_count += 1
                if no_new_count >= 3:
                    self._emit("Semua hasil sudah dimuat.", 75)
                    break
            else:
                no_new_count = 0

            # Scroll down
            await feed.evaluate("el => el.scrollTop = el.scrollHeight")
            await self._random_delay(1.5, 3)

            # Check if "end of list" marker appeared
            try:
                end_marker = self.page.locator('span.HlvSq')
                if await end_marker.count() > 0:
                    self._emit("Sudah mencapai akhir daftar.", 75)
                    break
            except Exception:
                pass

        return results

    async def _get_listing_detail(self, listing, name):
        """Klik listing dan extract detail info."""
        try:
            # Dapatkan judul panel detail saat ini untuk mendeteksi perubahan bisnis
            current_title = ""
            try:
                title_el = self.page.locator('div[role="main"] h1')
                count = await title_el.count()
                if count > 1:
                    current_title = (await title_el.last.inner_text()).strip()
                elif count == 1:
                    txt = (await title_el.first.inner_text()).strip()
                    if "hasil" not in txt.lower():
                        current_title = txt
            except Exception:
                pass

            # Scroll listing ke view dan klik secara aman
            await listing.scroll_into_view_if_needed()
            await self._random_delay(0.2, 0.5)

            # Lakukan klik dan tunggu hingga panel detail benar-benar terupdate ke bisnis baru
            clicked_successfully = False
            new_title = ""
            
            for attempt in range(3):
                try:
                    if attempt == 0:
                        await listing.click()
                    elif attempt == 1:
                        await listing.click(force=True)
                    else:
                        # Fallback menggunakan click via Javascript jika standard click terhalang
                        handle = await listing.element_handle()
                        if handle:
                            await self.page.evaluate("el => el.click()", handle)

                    # Tunggu hingga judul h1 berubah dari yang lama dan cocok dengan target
                    for _ in range(16):  # Coba selama 4 detik per klik
                        await asyncio.sleep(0.25)
                        title_el = self.page.locator('div[role="main"] h1')
                        count = await title_el.count()
                        
                        candidate_title = ""
                        if count > 1:
                            candidate_title = (await title_el.last.inner_text()).strip()
                        elif count == 1:
                            candidate_title = (await title_el.first.inner_text()).strip()
                        
                        if candidate_title and "hasil" not in candidate_title.lower() and "results" not in candidate_title.lower():
                            clean_candidate = candidate_title.lower()
                            clean_target = name.lower()

                            # Cocokkan nama bisnis, atau minimal ada perubahan judul dibanding bisnis sebelumnya (jika panel sudah terbuka)
                            if (clean_candidate in clean_target) or (clean_target in clean_candidate) or (current_title and candidate_title != current_title):
                                new_title = candidate_title
                                clicked_successfully = True
                                break
                    
                    if clicked_successfully:
                        break
                except Exception:
                    pass

            # Jika semua upaya klik gagal memicu pembaruan detail panel, tunggu div[role="main"] secara paksa
            if not clicked_successfully:
                try:
                    await self.page.wait_for_selector('div[role="main"]', timeout=5000)
                except Exception:
                    pass

            # Jika new_title kosong atau bernilai "Hasil"/"Results", gunakan bagian dari aria_label awal sebagai fallback aman
            clean_fallback_name = name
            for sep in ["·", "•", "|", "-"]:
                if sep in clean_fallback_name:
                    clean_fallback_name = clean_fallback_name.split(sep)[0].strip()

            detail = {
                "nama": new_title if (new_title and "hasil" not in new_title.lower() and "results" not in new_title.lower()) else clean_fallback_name,
                "alamat": "",
                "telepon": "",
                "website": "",
                "rating": "",
                "total_review": "",
                "kategori": "",
                "jam_buka": "",
            }

            # Ekstrak detail menggunakan helper terpusat
            await self._extract_details_from_panel(detail)

            # Go back to results list
            try:
                back_btn = self.page.locator('button[aria-label="Kembali"]')
                if await back_btn.count() == 0:
                    back_btn = self.page.locator('button[aria-label="Back"]')
                if await back_btn.count() > 0:
                    await back_btn.first.click()
                    await self._random_delay(1, 2)
            except Exception:
                await self.page.go_back()
                await self._random_delay(1, 2)

            return detail

        except Exception as e:
            # Try going back
            try:
                back_btn = self.page.locator('button[aria-label="Kembali"]')
                if await back_btn.count() == 0:
                    back_btn = self.page.locator('button[aria-label="Back"]')
                if await back_btn.count() > 0:
                    await back_btn.first.click()
                    await self._random_delay(1, 2)
            except Exception:
                pass
            return None

    async def _extract_details_from_panel(self, detail):
        """Mengekstrak semua field detail bisnis yang sedang aktif dari panel utama."""
        # Gunakan panel detail terakhir (karena panel detail berada di sebelah kanan dan dimuat belakangan)
        panel = self.page.locator('div[role="main"]').last

        # Extract rating
        try:
            rating_el = panel.locator('span[role="img"]').first
            rating_text = await rating_el.get_attribute("aria-label")
            if rating_text:
                rating_match = re.search(r'([\d,\.]+)', rating_text)
                if rating_match:
                    detail["rating"] = rating_match.group(1).replace(",", ".")
        except Exception:
            pass

        # Extract total reviews
        try:
            review_el = panel.locator('button[jsaction*="review"] span')
            if await review_el.count() > 0:
                review_text = await review_el.first.inner_text()
                review_match = re.search(r'([\d\.]+)', review_text.replace(".", ""))
                if review_match:
                    detail["total_review"] = review_match.group(1)
        except Exception:
            pass

        # Extract category
        try:
            cat_el = panel.locator('button[jsaction*="category"]')
            if await cat_el.count() > 0:
                detail["kategori"] = await cat_el.first.inner_text()
        except Exception:
            pass

        # Extract info items (address, phone, website, hours)
        info_buttons = panel.locator('button[data-item-id]')
        info_count = await info_buttons.count()

        for i in range(info_count):
            try:
                btn = info_buttons.nth(i)
                data_id = await btn.get_attribute("data-item-id")
                text = await btn.inner_text()
                text = text.strip()

                if not data_id or not text:
                    continue

                if data_id.startswith("address"):
                    detail["alamat"] = text
                elif data_id.startswith("phone"):
                    detail["telepon"] = text
                elif data_id.startswith("authority"):
                    detail["website"] = text
                elif data_id.startswith("oh"):  # opening hours
                    detail["jam_buka"] = text
            except Exception:
                continue

        # Also try extracting address from aria-label links
        if not detail["alamat"]:
            try:
                addr_el = panel.locator('button[data-item-id^="address"]')
                if await addr_el.count() > 0:
                    detail["alamat"] = await addr_el.first.get_attribute("aria-label") or ""
                    detail["alamat"] = detail["alamat"].replace("Alamat: ", "")
            except Exception:
                pass

        # Extract phone from aria-label if not found
        if not detail["telepon"]:
            try:
                phone_el = panel.locator('button[data-item-id^="phone"]')
                if await phone_el.count() > 0:
                    phone_label = await phone_el.first.get_attribute("aria-label") or ""
                    phone_label = phone_label.replace("Telepon: ", "").replace("Phone: ", "")
                    if phone_label:
                        detail["telepon"] = phone_label
            except Exception:
                pass

        return detail

    async def _extract_single_result(self):
        """Extract data jika hanya 1 hasil (langsung ke detail page)."""
        try:
            await self.page.wait_for_selector('div[role="main"]', timeout=5000)

            detail = {
                "nama": "",
                "alamat": "",
                "telepon": "",
                "website": "",
                "rating": "",
                "total_review": "",
                "kategori": "",
                "jam_buka": "",
            }

            # Get name from heading
            try:
                name_el = self.page.locator('div[role="main"] h1')
                if await name_el.count() > 0:
                    detail["nama"] = await name_el.first.inner_text()
            except Exception:
                pass

            if not detail["nama"]:
                return None

            # Ekstrak sisa detail menggunakan helper terpusat
            await self._extract_details_from_panel(detail)

            return detail
        except Exception:
            return None

    async def _random_delay(self, min_sec, max_sec):
        """Delay random untuk menghindari deteksi bot."""
        delay = random.uniform(min_sec, max_sec)
        await asyncio.sleep(delay)
