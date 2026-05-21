"""
Instagram Finder Module
Mencari akun Instagram bisnis menggunakan Google Search.
"""

import re
import time
import random
import requests
from bs4 import BeautifulSoup
from urllib.parse import unquote


class InstagramFinder:
    """Mencari akun Instagram bisnis melalui Google Search."""

    def __init__(self, progress_callback=None):
        self.progress_callback = progress_callback
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        })

    def _emit(self, message, percent=0, data=None):
        """Kirim progress update."""
        if self.progress_callback:
            self.progress_callback(message, percent, data)

    def find_accounts(self, businesses, city):
        """
        Cari akun Instagram untuk daftar bisnis.

        Args:
            businesses: List of dict dengan key 'nama'
            city: Nama kota

        Returns:
            Dict mapping nama bisnis -> username Instagram
        """
        total = len(businesses)
        found = 0

        for idx, biz in enumerate(businesses):
            name = biz.get("nama", "")
            if not name:
                continue

            self._emit(
                f"Mencari Instagram {idx + 1}/{total}: {name}",
                75 + int((idx / total) * 20)
            )

            username = self._search_instagram(name, city)
            if username:
                biz["instagram"] = f"@{username}"
                found += 1
            else:
                biz["instagram"] = biz.get("instagram", "")

            # Random delay between searches
            time.sleep(random.uniform(2, 5))

        self._emit(f"Ditemukan {found} akun Instagram dari {total} bisnis.", 95)
        return businesses

    def _search_instagram(self, business_name, city):
        """
        Cari akun Instagram satu bisnis via Google.

        Args:
            business_name: Nama bisnis
            city: Nama kota

        Returns:
            Username Instagram (tanpa @) atau None
        """
        # Clean business name
        clean_name = re.sub(r'[^\w\s]', '', business_name).strip()
        queries = [
            f'site:instagram.com "{clean_name}" "{city}"',
            f'instagram "{clean_name}" {city}',
        ]

        for query in queries:
            try:
                username = self._google_search(query, clean_name)
                if username:
                    return username
                time.sleep(random.uniform(1, 2))
            except Exception:
                continue

        return None

    def _google_search(self, query, business_name):
        """
        Lakukan Google search dan cari link Instagram.

        Args:
            query: Query pencarian
            business_name: Nama bisnis untuk validasi

        Returns:
            Username Instagram atau None
        """
        try:
            params = {
                "q": query,
                "num": 5,
                "hl": "id",
            }

            response = self.session.get(
                "https://www.google.com/search",
                params=params,
                timeout=10
            )

            if response.status_code != 200:
                return None

            soup = BeautifulSoup(response.text, "lxml")

            # Find Instagram links in search results
            links = soup.find_all("a", href=True)
            for link in links:
                href = link.get("href", "")

                # Extract URL from Google redirect
                if "/url?q=" in href:
                    href = href.split("/url?q=")[1].split("&")[0]
                    href = unquote(href)

                # Check if it's an Instagram profile link
                ig_match = re.search(
                    r'instagram\.com/([a-zA-Z0-9_.]+)/?',
                    href
                )
                if ig_match:
                    username = ig_match.group(1).lower()

                    # Filter out generic Instagram pages
                    excluded = {
                        "p", "explore", "reel", "reels", "stories",
                        "accounts", "directory", "about", "legal",
                        "developer", "support", "privacy", "terms",
                        "help", "tags", "locations",
                    }
                    if username not in excluded and len(username) > 1:
                        return username

            return None

        except requests.RequestException:
            return None
        except Exception:
            return None
