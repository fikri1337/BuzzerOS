import random
import time
from collections.abc import Callable

from collections.abc import Callable

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from src.accounts import Account
from src.targets import build_post_url_variants



VIEWPORT = {"width": 1280, "height": 720}

CREATE_URL = "https://www.instagram.com/create/select/"





class BrowserSession:

    def __init__(self, headless: bool = True, window_slot: int | None = None):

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
            from src.stealth import window_grid_position

            x, y, width, height = window_grid_position(self.window_slot)
            launch_args.append(f"--window-position={x},{y}")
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

        context_options: dict = {
            "viewport": VIEWPORT,
            "user_agent": account.user_agent,
            "locale": "en-US",
        }
        if account.proxy:
            context_options["proxy"] = account.proxy

        context = self._browser.new_context(**context_options)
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





def open_instagram(context: BrowserContext) -> Page:

    page = context.new_page()

    page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=60000)

    page.wait_for_timeout(2000)

    dismiss_popups(page)

    return page





def open_create_post(page: Page) -> None:

    """Buka halaman upload postingan Instagram."""

    page.goto(CREATE_URL, wait_until="domcontentloaded", timeout=60000)

    page.wait_for_timeout(2000)

    dismiss_popups(page)



    file_input = page.locator('input[type="file"]')

    if file_input.count() == 0:

        # Fallback: klik Create lalu Post di sidebar

        create_btn = page.get_by_role("link", name="Create")

        if create_btn.count() == 0:

            create_btn = page.locator('svg[aria-label="New post"], svg[aria-label="New Post"]')

        if create_btn.count() > 0:

            create_btn.first.click(timeout=5000)

            page.wait_for_timeout(1000)



        post_item = page.get_by_text("Post", exact=True)

        if post_item.count() > 0:

            post_item.first.click(timeout=5000)

            page.wait_for_timeout(1000)



    file_input = page.locator('input[type="file"]')

    if file_input.count() == 0:

        raise RuntimeError(

            "Halaman buat posting tidak terbuka. "

            "Kemungkinan cookie expired atau akun tidak punya akses posting."

        )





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





COMMENT_INPUT_SELECTOR = (
    'textarea[aria-label^="Add a comment"], '
    'textarea[aria-label^="Tambahkan komentar"], '
    'textarea[placeholder^="Add a comment"], '
    'textarea[placeholder^="Tambahkan komentar"], '
    'textarea[placeholder^="Add a comment…"], '
    'div[contenteditable="true"][role="textbox"]'
)


def _count_comment_inputs(page: Page) -> int:
    return page.locator(COMMENT_INPUT_SELECTOR).count()


def _try_open_comment_panel(page: Page) -> None:
    if _count_comment_inputs(page) > 0:
        return

    for label in ("Comment", "Komentar", "Comments"):
        marker = page.locator(f'svg[aria-label="{label}"]')
        if marker.count() > 0:
            try:
                marker.first.click(timeout=3000)
                page.wait_for_timeout(1500)
            except Exception:
                pass
            break


def open_post_for_comment(
    page: Page,
    url: str,
    log: Callable[[str], None] | None = None,
) -> str:
    """Buka postingan sampai kolom komentar tersedia. Mengembalikan URL final."""
    writer = log or (lambda _: None)
    for candidate in build_post_url_variants(url):
        page.goto(candidate, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        dismiss_popups(page)
        _try_open_comment_panel(page)
        if _count_comment_inputs(page) > 0:
            if page.url.split("?", 1)[0].rstrip("/") + "/" != candidate:
                writer(f"  Membuka {page.url} (layout komentar tersedia)")
            return page.url

    raise RuntimeError(
        "Kolom komentar tidak ditemukan di postingan. "
        "Pastikan akun bisa mengakses postingan dan URL valid."
    )


def open_post_for_like(
    page: Page,
    url: str,
    log: Callable[[str], None] | None = None,
) -> str:
    """Buka postingan sampai tombol like tersedia. Mengembalikan URL final."""
    writer = log or (lambda _: None)
    for candidate in build_post_url_variants(url):
        page.goto(candidate, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        dismiss_popups(page)
        if _is_post_liked(page) or _find_main_like_button(page) is not None:
            if page.url.split("?", 1)[0].rstrip("/") + "/" != candidate:
                writer(f"  Membuka {page.url} (tombol like tersedia)")
            return page.url

    page.goto(build_post_url_variants(url)[0], wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(3000)
    dismiss_popups(page)
    return page.url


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

    for _ in range(4):
        if page.get_by_text(snippet, exact=False).count() > 0:
            return True
        page.wait_for_timeout(1500)
    return False


def _find_comment_submit_button(page: Page, comment_box) -> object | None:
    """
    Tombol kirim komentar dekat textarea saja.
    JANGAN pakai name='Post' tanpa exact=True — itu kena tombol 'Repost'.
    """
    box = comment_box.first
    box_rect = box.bounding_box()
    if not box_rect:
        return None

    for button_name in ("Post", "Kirim"):
        buttons = page.get_by_role("button", name=button_name, exact=True)
        for index in range(buttons.count()):
            btn = buttons.nth(index)
            rect = btn.bounding_box()
            if not rect:
                continue
            close_vertically = abs(rect["y"] - box_rect["y"]) < 140
            close_horizontally = abs(rect["x"] - box_rect["x"]) < 500
            if close_vertically and close_horizontally:
                return btn
    return None


def post_comment(page: Page, comment: str) -> None:
    comment_box = page.locator(COMMENT_INPUT_SELECTOR)
    _try_open_comment_panel(page)

    if comment_box.count() == 0:
        raise RuntimeError("Kolom komentar tidak ditemukan di postingan.")

    box = comment_box.first
    box.click(timeout=10000)
    box.fill(comment)
    page.wait_for_timeout(500)

    # Enter = cara paling aman (hindari klik tombol Repost yang match 'Post')
    box.press("Enter")
    page.wait_for_timeout(1500)

    if not _verify_comment_visible(page, comment):
        submit = _find_comment_submit_button(page, comment_box)
        if submit is not None:
            submit.click(timeout=5000)
        else:
            box.press("Enter")

    page.wait_for_timeout(2000)
    _raise_if_comment_blocked(page)

    if not _verify_comment_visible(page, comment):
        raise RuntimeError(
            "Komentar tidak terlihat di postingan setelah dikirim. "
            "Kemungkinan diblokir Instagram, rate limit, atau tombol Post gagal."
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
        try:
            locator.first.click(timeout=10000)
            page.wait_for_timeout(1200)
            return
        except Exception:
            continue
    raise RuntimeError("Menu titik 3 (Options) tidak ditemukan di profil.")


def _click_report_menu_item(page: Page) -> None:
    labels = ("Report", "Laporkan")
    for label in labels:
        item = page.get_by_role("button", name=label, exact=False)
        if item.count() == 0:
            item = page.get_by_text(label, exact=True)
        if item.count() == 0:
            continue
        try:
            item.first.click(timeout=10000)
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
    page.wait_for_timeout(1200)
    labels = ("Report account", "Laporkan akun", "Report Account", "Laporkan Akun")
    for label in labels:
        item = page.get_by_role("button", name=label, exact=False)
        if item.count() == 0:
            item = page.get_by_text(label, exact=False)
        if item.count() == 0:
            continue
        try:
            item.first.click(timeout=10000)
            page.wait_for_timeout(1500)
            return
        except Exception:
            continue
    raise RuntimeError('Tombol "Report account" / "Laporkan akun" tidak ditemukan.')


def _click_inappropriate_content_reason(page: Page) -> str:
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
            item.first.click(timeout=10000)
            page.wait_for_timeout(1500)
            return label
        except Exception:
            continue
    raise RuntimeError(
        'Alasan "It\'s posting content that shouldn\'t be on Instagram" tidak ditemukan.'
    )


def _click_false_information_reason(page: Page) -> str:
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
            item.first.click(timeout=10000)
            page.wait_for_timeout(1500)
            return label
        except Exception:
            continue
    raise RuntimeError('Alasan "False information" / "Informasi palsu" tidak ditemukan.')


def _click_close_button(page: Page) -> None:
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
            item.first.click(timeout=10000)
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
