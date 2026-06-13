"""Script diagnostik - jalankan sekali untuk cek alur posting."""
from pathlib import Path

from src.accounts import list_images, load_accounts
from src.browser import (
    BrowserSession,
    click_next_buttons,
    click_share,
    dismiss_popups,
    fill_caption,
    upload_image,
)
from src.runner import open_account_page

ROOT = Path(__file__).parent


def main() -> None:
    accounts = load_accounts()
    images = list_images()
    account = accounts[0]
    image = images[0]

    print(f"Akun: {account.name}")
    print(f"Gambar: {image.name}")

    with BrowserSession(headless=False) as browser:
        page, context, err = open_account_page(browser, account)
        if err:
            print(f"GAGAL login: [{err.error_code}] {err.message}")
            return

        try:
            print("Step 1: Login - OK")
            dismiss_popups(page)

            print("Step 2: Upload gambar...")
            upload_image(page, str(image))
            print("Step 2: OK")

            print("Step 3: Klik Next...")
            click_next_buttons(page)
            print("Step 3: OK")

            print("Step 4: Isi caption...")
            fill_caption(page, "test posting empas guard")
            print("Step 4: OK")

            print("Step 5: Klik Share...")
            click_share(page)
            print("Step 5: OK - SELESAI")
        except Exception as e:
            print(f"GAGAL: {type(e).__name__}: {e}")
            debug_dir = ROOT / "debug"
            debug_dir.mkdir(exist_ok=True)
            shot = debug_dir / "fail_screenshot.png"
            page.screenshot(path=str(shot), full_page=True)
            print(f"Screenshot disimpan: {shot}")
        finally:
            context.close()


if __name__ == "__main__":
    main()
