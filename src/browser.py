import random
import re
import time
from collections.abc import Callable

from playwright.sync_api import Browser, BrowserContext, Locator, Page, Playwright, sync_playwright

from src.accounts import Account
from src.fingerprint import get_locale_for_account, get_viewport_for_account
from src.instagram_urls import (
    canonical_post_url,
    extract_media_shortcode,
    is_reels_style_url,
    normalize_post_url,
)
from src.paths import DEBUG_DIR
from src.stealth import (
    apply_stealth_context,
    human_click,
    human_pause,
    human_type,
    window_grid_position,
)

FOCUS_COMMENT_JS = """
() => {
  const selectors = [
    'textarea[aria-label*="comment" i]',
    'textarea[aria-label*="komentar" i]',
    'textarea[placeholder*="comment" i]',
    'textarea[placeholder*="komentar" i]',
    'div[contenteditable="true"][role="textbox"]',
    'form textarea',
    'main textarea',
    'article textarea',
  ];
  for (const selector of selectors) {
    const nodes = document.querySelectorAll(selector);
    for (const el of nodes) {
      const rect = el.getBoundingClientRect();
      if (rect.width < 2 && rect.height < 2) continue;
      el.scrollIntoView({ block: 'center', inline: 'nearest' });
      el.focus();
      el.click();
      return selector;
    }
  }
  return null;
}
"""

CREATE_URL = "https://www.instagram.com/create/select/"





class BrowserSession:

    def __init__(self, headless: bool = False, window_slot: int | None = None):

        self._playwright: Playwright | None = None

        self._browser: Browser | None = None

        self.headless = headless

        self.window_slot = window_slot



    def __enter__(self) -> "BrowserSession":

        self._playwright = sync_playwright().start()

        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
        ]
        if not self.headless and self.window_slot is not None:
            x, y, width, height = window_grid_position(self.window_slot)
            launch_args.append(f"--window-position={x},{y}")
            # Jendela cukup besar agar layout desktop IG (kolom komentar) selalu muncul
            launch_args.append(f"--window-size={width},{height}")

        self._browser = self._playwright.chromium.launch(
            headless=self.headless,
            ignore_default_args=["--enable-automation"],
            args=launch_args,
        )

        return self



    def __exit__(self, exc_type, exc, tb) -> None:

        if self._browser:

            self._browser.close()

        if self._playwright:

            self._playwright.stop()



    def new_context_for_account(self, account: Account) -> BrowserContext:
        if not self._browser:
            raise RuntimeError("Browser belum diinisialisasi.")

        # Viewport desktop — layout mobile sempit tidak punya kolom komentar terlihat
        viewport = get_viewport_for_account(account.name)
        context_options: dict = {
            "viewport": viewport,
            "user_agent": account.user_agent,
            "locale": get_locale_for_account(account.name),
            "timezone_id": "Asia/Jakarta",
            "color_scheme": "light",
        }
        if account.proxy:
            context_options["proxy"] = account.proxy

        context = self._browser.new_context(**context_options)
        apply_stealth_context(context)
        context.add_cookies(account.cookies)
        return context





def random_delay(
    min_seconds: int = 30,
    max_seconds: int = 60,
    log: Callable[[str], None] | None = None,
) -> None:
    delay = random.randint(min_seconds, max_seconds)
    message = f"  Menunggu {delay} detik sebelum akun berikutnya..."
    if log:
        log(message)
    else:
        print(message)
    time.sleep(delay)





def dismiss_popups(page: Page) -> None:

    for label in ("Not Now", "Not now", "Batal", "Cancel", "Tutup"):

        button = page.get_by_role("button", name=label)

        if button.count() > 0:

            try:

                button.first.click(timeout=2000)

            except Exception:

                pass


def _scroll_post_panel(page: Page) -> None:
    page.evaluate(
        """() => {
          const main = document.querySelector("main") || document.body;
          main.scrollTop = main.scrollHeight;
          window.scrollTo(0, document.body.scrollHeight);
        }"""
    )
    page.wait_for_timeout(600)


def _open_comment_area_if_collapsed(page: Page) -> None:
    _scroll_post_panel(page)

    for label in ("View all comments", "Lihat semua komentar", "View more comments"):
        link = page.get_by_text(label, exact=False)
        if link.count() > 0:
            try:
                link.first.click(timeout=2500)
                page.wait_for_timeout(1200)
                return
            except Exception:
                pass

    for label in ("Comment", "Komentar", "Comments"):
        marker = page.locator(f'svg[aria-label="{label}"]')
        for index in range(marker.count()):
            try:
                marker.nth(index).click(timeout=2500)
                page.wait_for_timeout(1200)
                if _comment_input_locator(page).count() > 0:
                    return
            except Exception:
                pass

    for label in ("Add a comment", "Tambahkan komentar", "Add a comment…"):
        trigger = page.get_by_text(label, exact=False)
        if trigger.count() > 0:
            try:
                trigger.first.click(timeout=2500)
                page.wait_for_timeout(800)
                return
            except Exception:
                pass


def _ensure_classic_post_view(
    page: Page,
    canonical_url: str,
    log: Callable[[str], None] | None = None,
) -> None:
    current = page.url
    if is_reels_style_url(current):
        shortcode = extract_media_shortcode(current) or extract_media_shortcode(canonical_url)
        if shortcode:
            target = canonical_post_url(shortcode)
            if log:
                log(f"  Tampilan Reels terdeteksi — paksa buka {target}")
            page.goto(target, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2000)
            dismiss_popups(page)

    _open_comment_area_if_collapsed(page)


def open_instagram_post(
    page: Page,
    url: str,
    log: Callable[[str], None] | None = None,
) -> str:
    """Buka postingan dengan URL /p/ agar layout komentar sama di semua akun."""
    canonical = normalize_post_url(url)
    if canonical.rstrip("/") != url.strip().rstrip("/"):
        if log:
            log(f"  URL disamakan ke /p/: {canonical}")

    for _ in range(2):
        page.goto(canonical, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(2500)
        dismiss_popups(page)
        _ensure_classic_post_view(page, canonical, log)
        _open_comment_area_if_collapsed(page)
        if not is_reels_style_url(page.url):
            break
        shortcode = extract_media_shortcode(canonical)
        if not shortcode:
            break
        canonical = canonical_post_url(shortcode)

    return canonical


def open_instagram(context: BrowserContext) -> Page:

    page = context.new_page()

    page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)

    page.wait_for_timeout(2000)

    dismiss_popups(page)

    return page





def _create_post_login_redirect(page: Page) -> bool:
    url = page.url.lower()
    if "/accounts/login" in url or "/accounts/signup" in url:
        return True
    if page.locator('input[name="username"]').count() > 0:
        return True
    if page.locator('input[name="password"]').count() > 0:
        return True
    return False


def _wait_for_file_input(page: Page, timeout_ms: int = 10000) -> bool:
    file_input = page.locator('input[type="file"]')
    try:
        file_input.first.wait_for(state="attached", timeout=timeout_ms)
        return file_input.count() > 0
    except Exception:
        return file_input.count() > 0


def _open_create_via_sidebar(page: Page) -> None:
    for label in ("Create", "Buat"):
        create_btn = page.get_by_role("link", name=label)
        if create_btn.count() > 0:
            try:
                human_click(create_btn.first, page)
                page.wait_for_timeout(1200)
                break
            except Exception:
                pass

    for selector in (
        'svg[aria-label="New post"]',
        'svg[aria-label="New Post"]',
        'svg[aria-label="Buat"]',
        'svg[aria-label="Create"]',
        'a[href*="/create/"]',
    ):
        icon = page.locator(selector)
        if icon.count() > 0:
            try:
                human_click(icon.first, page)
                page.wait_for_timeout(1200)
                break
            except Exception:
                pass

    for label in ("Post", "Postingan"):
        post_item = page.get_by_text(label, exact=True)
        if post_item.count() > 0:
            try:
                human_click(post_item.first, page)
                page.wait_for_timeout(1200)
                break
            except Exception:
                pass


def open_create_post(page: Page) -> None:
    """Buka halaman upload postingan Instagram."""
    last_error = (
        "Halaman buat posting tidak terbuka. "
        "Kemungkinan cookie expired atau akun tidak punya akses posting."
    )

    for attempt in range(2):
        page.goto(CREATE_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000 if attempt else 2500)
        dismiss_popups(page)

        if _create_post_login_redirect(page):
            raise RuntimeError(
                "Cookie expired — halaman buat posting mengarahkan ke login. "
                "Export cookie baru untuk akun ini."
            )

        if _wait_for_file_input(page, timeout_ms=8000):
            return

        _open_create_via_sidebar(page)
        if _wait_for_file_input(page, timeout_ms=8000):
            return

        if attempt == 0:
            page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2000)
            dismiss_popups(page)

    raise RuntimeError(last_error)





def upload_image(page: Page, image_path: str) -> None:

    open_create_post(page)

    file_input = page.locator('input[type="file"]')

    file_input.first.set_input_files(image_path)

    page.wait_for_timeout(3000)





def click_next_buttons(page: Page, times: int = 1) -> None:

    for _ in range(times):

        next_button = page.get_by_role("button", name="Next")

        if next_button.count() == 0:

            next_button = page.get_by_text("Next", exact=True)

        if next_button.count() == 0:

            break

        next_button.first.click(timeout=10000)

        page.wait_for_timeout(2000)





def fill_caption(page: Page, caption: str) -> None:

    caption_box = page.locator(

        'textarea[aria-label^="Write a caption"], '

        'textarea[aria-label^="Tulis keterangan"], '

        'div[aria-label^="Write a caption"][contenteditable="true"], '

        'div[contenteditable="true"][role="textbox"], '

        "textarea"

    )

    if caption_box.count() == 0:

        raise RuntimeError("Kolom caption tidak ditemukan.")

    caption_box.first.click(timeout=5000)

    caption_box.first.fill(caption)

    page.wait_for_timeout(1000)





def click_share(page: Page) -> None:

    share_button = page.get_by_role("button", name="Share")

    if share_button.count() == 0:

        share_button = page.get_by_text("Share", exact=True)

    if share_button.count() == 0:

        share_button = page.get_by_role("button", name="Bagikan")

    if share_button.count() == 0:

        share_button = page.get_by_text("Bagikan", exact=True)

    if share_button.count() == 0:

        raise RuntimeError("Tombol Share/Bagikan tidak ditemukan.")

    share_button.first.click(timeout=10000)

    page.wait_for_timeout(5000)





def _raise_if_comment_blocked(page: Page) -> None:
    blocked_texts = (
        "Couldn't post",
        "Couldn’t post",
        "Try Again",
        "Coba Lagi",
        "commenting has been limited",
        "komentar dibatasi",
        "action blocked",
        "terlalu banyak",
    )
    for text in blocked_texts:
        if page.get_by_text(text, exact=False).count() > 0:
            raise RuntimeError(f"Instagram menolak komentar ({text}).")


def _comment_snippet(comment: str) -> str:
    text = comment.strip()
    if not text:
        return ""
    first_line = text.splitlines()[0].strip()
    return first_line or text[:40]


def _verify_comment_visible(page: Page, comment: str) -> bool:
    snippet = _comment_snippet(comment)
    if len(snippet) < 2:
        return False

    for _ in range(5):
        if page.get_by_text(snippet, exact=False).count() > 0:
            return True
        page.wait_for_timeout(1200)
    return False


def _comment_box_cleared(box: Locator) -> bool:
    try:
        value = box.input_value(timeout=2000)
        return len(value.strip()) == 0
    except Exception:
        try:
            return len(box.inner_text(timeout=2000).strip()) == 0
        except Exception:
            return False


def _submit_comment(page: Page, box: Locator) -> None:
    """Kirim komentar — Instagram desktop butuh klik Post, Enter sering tidak cukup."""
    submit = _find_comment_submit_button(page, box)
    if submit is not None:
        human_click(submit, page)
        page.wait_for_timeout(2000)
        return

    box.press("Enter")
    page.wait_for_timeout(2000)


def _usable_comment_box(candidate: Locator) -> bool:
    try:
        if not candidate.is_visible():
            return False
        rect = candidate.bounding_box()
        if not rect:
            return False
        return rect["width"] >= 40 and rect["height"] >= 8
    except Exception:
        return False


def _find_comment_submit_button(page: Page, box: Locator) -> object | None:
    """
    Tombol kirim komentar dekat textarea saja.
    JANGAN pakai name='Post' tanpa exact=True — itu kena tombol 'Repost'.
    """
    box_rect = box.bounding_box()
    if not box_rect:
        return None

    candidates: list = []
    for button_name in ("Post", "Kirim"):
        candidates.extend(
            [
                page.get_by_role("button", name=button_name, exact=True),
                page.get_by_text(button_name, exact=True),
            ]
        )

    best = None
    best_dist = 9999.0
    for locator in candidates:
        for index in range(locator.count()):
            btn = locator.nth(index)
            try:
                if not btn.is_visible():
                    continue
            except Exception:
                continue
            rect = btn.bounding_box()
            if not rect or rect["width"] < 8:
                continue
            dy = abs(rect["y"] - box_rect["y"])
            dx = abs(rect["x"] - box_rect["x"])
            if dy < 200 and dx < 600:
                dist = dy + dx * 0.1
                if dist < best_dist:
                    best_dist = dist
                    best = btn
    return best


def _comment_input_locator(page: Page) -> Locator:
    return page.locator(
        'textarea[aria-label*="comment" i], '
        'textarea[aria-label*="komentar" i], '
        'textarea[placeholder*="comment" i], '
        'textarea[placeholder*="komentar" i], '
        'div[contenteditable="true"][aria-label*="comment" i], '
        'div[contenteditable="true"][aria-label*="komentar" i], '
        'div[contenteditable="true"][role="textbox"], '
        'form textarea, '
        'main textarea, '
        'article textarea'
    )


def _save_debug_screenshot(page: Page, label: str) -> str | None:
    try:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", label)[:60]
        path = DEBUG_DIR / f"comment_{safe}_{int(time.time())}.png"
        page.screenshot(path=str(path), full_page=True)
        return str(path)
    except Exception:
        return None


def _wait_for_post_shell(page: Page) -> None:
    for selector in ("article", "main", 'img[alt]', 'video'):
        try:
            page.wait_for_selector(selector, timeout=8000)
            return
        except Exception:
            continue
    page.wait_for_timeout(2000)


def _raise_if_comments_disabled(page: Page) -> None:
    blocked = (
        "comments on this post have been limited",
        "komentar pada postingan ini dibatasi",
        "commenting has been turned off",
        "komentar telah dimatikan",
        "log in to continue",
        "login to continue",
        "masuk untuk melanjutkan",
    )
    for text in blocked:
        if page.get_by_text(text, exact=False).count() > 0:
            raise RuntimeError(f"Komentar tidak tersedia di postingan ini ({text}).")


def _resolve_comment_box(page: Page) -> Locator:
    _raise_if_comments_disabled(page)
    _wait_for_post_shell(page)

    for attempt in range(8):
        page.evaluate(FOCUS_COMMENT_JS)
        page.wait_for_timeout(800)

        locators = [
            page.get_by_placeholder(re.compile(r"add a comment|tambahkan komentar", re.I)),
            page.get_by_role("textbox", name=re.compile(r"add a comment|tambahkan komentar|comment|komentar", re.I)),
            _comment_input_locator(page),
            page.locator('textarea[aria-label*="comment" i], textarea[aria-label*="komentar" i]'),
        ]
        for locator in locators:
            if locator.count() == 0:
                continue
            for index in range(locator.count()):
                candidate = locator.nth(index)
                try:
                    if not _usable_comment_box(candidate):
                        continue
                    candidate.scroll_into_view_if_needed(timeout=3000)
                    return candidate
                except Exception:
                    continue

        _open_comment_area_if_collapsed(page)
        _scroll_post_panel(page)
        page.wait_for_timeout(1200)

    shot = _save_debug_screenshot(page, "not_found")
    detail = f" Screenshot: {shot}" if shot else ""
    raise RuntimeError(
        "Kolom komentar tidak ditemukan di postingan."
        f"{detail} Pastikan akun bisa akses postingan dan komentar tidak dimatikan."
    )


def post_comment(page: Page, comment: str) -> None:
    if is_reels_style_url(page.url):
        shortcode = extract_media_shortcode(page.url)
        if shortcode:
            page.goto(canonical_post_url(shortcode), wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2000)
            dismiss_popups(page)

    box = _resolve_comment_box(page)
    human_type(box, comment, page)
    human_pause(400, 900)
    _submit_comment(page, box)
    _raise_if_comment_blocked(page)

    if _verify_comment_visible(page, comment) or _comment_box_cleared(box):
        return

    # Satu kali retry: fokus ulang + Post
    box = _resolve_comment_box(page)
    human_type(box, comment, page)
    human_pause(300, 600)
    _submit_comment(page, box)
    _raise_if_comment_blocked(page)

    if _verify_comment_visible(page, comment) or _comment_box_cleared(box):
        return

    shot = _save_debug_screenshot(page, "submit_fail")
    detail = f" Screenshot: {shot}" if shot else ""
    raise RuntimeError(
        "Komentar tidak terlihat di postingan setelah dikirim."
        f"{detail} Kemungkinan diblokir Instagram, rate limit, atau tombol Post gagal."
    )




def _comment_marker_selector() -> str:
    return 'svg[aria-label="Comment"], svg[aria-label="Komentar"]'


def _is_post_liked(page: Page) -> bool:
    liked = page.locator(
        f'[role="button"]:has(svg[aria-label="Unlike"]):near({_comment_marker_selector()}, 250), '
        f'[role="button"]:has(svg[aria-label="Batal Suka"]):near({_comment_marker_selector()}, 250)'
    )
    return liked.count() > 0


def _find_main_like_button(page: Page):
    comment_marker = _comment_marker_selector()
    selectors = [
        f'[role="button"]:has(svg[aria-label="Like"]):near({comment_marker}, 250)',
        f'[role="button"]:has(svg[aria-label="Suka"]):near({comment_marker}, 250)',
        '[role="button"]:has(svg[aria-label="Like"])',
        '[role="button"]:has(svg[aria-label="Suka"])',
    ]
    for selector in selectors:
        button = page.locator(selector)
        if button.count() > 0:
            return button.first
    return None


def like_post(page: Page) -> str:
    page.wait_for_timeout(1500)

    if _is_post_liked(page):
        return "Sudah di-like sebelumnya."

    like_button = _find_main_like_button(page)
    if like_button is None:
        raise RuntimeError("Tombol like tidak ditemukan di postingan.")

    like_button.click(timeout=10000)
    page.wait_for_timeout(2000)

    if _is_post_liked(page):
        return "Postingan berhasil di-like."

    return "Tombol like diklik."


def _is_already_following(page: Page) -> bool:
    for label in ("Following", "Mengikuti", "Requested", "Diminta"):
        if page.get_by_role("button", name=label).count() > 0:
            return True
    return False


def follow_user(page: Page, username: str) -> str:
    from src.targets import profile_url

    page.goto(profile_url(username), wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(3000)
    dismiss_popups(page)

    if page.get_by_text("Sorry, this page isn't available").count() > 0:
        raise RuntimeError(f"Akun @{username} tidak ditemukan.")
    if page.get_by_text("Maaf, halaman ini tidak tersedia").count() > 0:
        raise RuntimeError(f"Akun @{username} tidak ditemukan.")

    if _is_already_following(page):
        return f"Sudah follow @{username} sebelumnya."

    follow_button = page.get_by_role("button", name="Follow")
    if follow_button.count() == 0:
        follow_button = page.get_by_role("button", name="Ikuti")
    if follow_button.count() == 0:
        follow_button = page.locator('button:has-text("Follow")')
    if follow_button.count() == 0:
        follow_button = page.locator('button:has-text("Ikuti")')
    if follow_button.count() == 0:
        raise RuntimeError(f"Tombol follow tidak ditemukan di profil @{username}.")

    follow_button.first.click(timeout=10000)
    page.wait_for_timeout(2000)

    if _is_already_following(page):
        return f"Berhasil follow @{username}."

    return f"Tombol follow diklik untuk @{username}."


def _open_profile_options_menu(page: Page) -> None:
    selectors = [
        '[role="button"]:has(svg[aria-label="Options"])',
        '[role="button"]:has(svg[aria-label="Opsi"])',
        'button:has(svg[aria-label="Options"])',
        'button:has(svg[aria-label="Opsi"])',
        'svg[aria-label="Options"]',
        'svg[aria-label="Opsi"]',
    ]
    for selector in selectors:
        locator = page.locator(selector)
        if locator.count() == 0:
            continue
        target = locator.first
        try:
            human_click(target, page)
            page.wait_for_timeout(1200)
            return
        except Exception:
            continue
    raise RuntimeError("Menu titik 3 (Options) tidak ditemukan di profil.")


def _click_report_menu_item(page: Page) -> None:
    """Klik Report — menu tepat di atas Share to di profil Instagram."""
    labels = ("Report", "Laporkan")
    for label in labels:
        item = page.get_by_role("button", name=label, exact=False)
        if item.count() == 0:
            item = page.get_by_text(label, exact=True)
        if item.count() == 0:
            continue
        try:
            human_click(item.first, page)
            page.wait_for_timeout(1500)
            return
        except Exception:
            continue
    raise RuntimeError('Menu "Report" / "Laporkan" tidak ditemukan di profil.')


def _report_panel_visible(page: Page) -> bool:
    markers = (
        "Report",
        "Laporkan",
        "Why are you reporting",
        "Mengapa Anda melaporkan",
        "Submit a report",
        "Kirim laporan",
    )
    for text in markers:
        if page.get_by_text(text, exact=False).count() > 0:
            return True
    return page.locator('[role="dialog"]').count() > 0


def _click_report_account_button(page: Page) -> None:
    """Klik Report account — tombol paling bawah di panel setelah Report."""
    page.wait_for_timeout(1200)
    labels = ("Report account", "Laporkan akun", "Report Account", "Laporkan Akun")
    for label in labels:
        item = page.get_by_role("button", name=label, exact=False)
        if item.count() == 0:
            item = page.get_by_text(label, exact=False)
        if item.count() == 0:
            continue
        try:
            human_click(item.first, page)
            page.wait_for_timeout(1500)
            return
        except Exception:
            continue
    raise RuntimeError('Tombol "Report account" / "Laporkan akun" tidak ditemukan.')


def _click_inappropriate_content_reason(page: Page) -> str:
    """Klik alasan laporan: posting konten yang tidak seharusnya ada di Instagram."""
    page.wait_for_timeout(1200)
    labels = (
        "It's posting content that shouldn't be on Instagram",
        "It is posting content that shouldn't be on Instagram",
        "posting content that shouldn't be on Instagram",
        "Memposting konten yang tidak seharusnya ada di Instagram",
        "Mem-posting konten yang tidak seharusnya ada di Instagram",
        "Posting konten yang tidak seharusnya ada di Instagram",
        "memposting konten yang tidak seharusnya ada di Instagram",
    )
    for label in labels:
        item = page.get_by_role("button", name=label, exact=False)
        if item.count() == 0:
            item = page.get_by_text(label, exact=False)
        if item.count() == 0:
            continue
        try:
            human_click(item.first, page)
            page.wait_for_timeout(1500)
            return label
        except Exception:
            continue
    raise RuntimeError(
        'Alasan "It\'s posting content that shouldn\'t be on Instagram" tidak ditemukan.'
    )


def _click_false_information_reason(page: Page) -> str:
    """Klik alasan laporan: False information."""
    page.wait_for_timeout(1200)
    labels = (
        "False information",
        "false information",
        "Informasi palsu",
        "informasi palsu",
        "Informasi yang salah",
        "informasi yang salah",
    )
    for label in labels:
        item = page.get_by_role("button", name=label, exact=False)
        if item.count() == 0:
            item = page.get_by_text(label, exact=False)
        if item.count() == 0:
            continue
        try:
            human_click(item.first, page)
            page.wait_for_timeout(1500)
            return label
        except Exception:
            continue
    raise RuntimeError('Alasan "False information" / "Informasi palsu" tidak ditemukan.')


def _click_close_button(page: Page) -> None:
    """Klik tombol Close untuk menutup dialog laporan."""
    page.wait_for_timeout(1200)
    labels = ("Close", "Tutup", "close", "tutup")
    for label in labels:
        item = page.get_by_role("button", name=label, exact=True)
        if item.count() == 0:
            item = page.get_by_role("button", name=label, exact=False)
        if item.count() == 0:
            item = page.get_by_text(label, exact=True)
        if item.count() == 0:
            continue
        try:
            human_click(item.first, page)
            page.wait_for_timeout(1500)
            return
        except Exception:
            continue
    raise RuntimeError('Tombol "Close" / "Tutup" tidak ditemukan.')


def share_profile_via_menu(page: Page, username: str) -> str:
    from src.targets import profile_url

    page.goto(profile_url(username), wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)
    dismiss_popups(page)

    if page.get_by_text("Sorry, this page isn't available").count() > 0:
        raise RuntimeError(f"Akun @{username} tidak ditemukan.")
    if page.get_by_text("Maaf, halaman ini tidak tersedia").count() > 0:
        raise RuntimeError(f"Akun @{username} tidak ditemukan.")

    _open_profile_options_menu(page)
    _click_report_menu_item(page)

    if not _report_panel_visible(page):
        raise RuntimeError("Panel Report tidak muncul setelah menu diklik.")

    _click_report_account_button(page)
    reason = _click_inappropriate_content_reason(page)
    sub_reason = _click_false_information_reason(page)
    _click_close_button(page)
    return (
        f'Report → Report account → "{reason}" → "{sub_reason}" → Close '
        f'untuk profil @{username}.'
    )


