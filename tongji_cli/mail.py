"""Read the inbox rendered by Tongji's Coremail web client."""
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect

from tongji_cli.common import QueryUnavailable

ENTRY = "https://mail.tongji.edu.cn/"
HOST = urlsplit(ENTRY).hostname
APP_PATH = "/coremail/XT/index.jsp"


def configure(commands):
    mailbox = commands.add_parser("mail", help="同济邮箱收件箱和邮件正文")
    actions = mailbox.add_subparsers(dest="operation", required=True)
    inbox = actions.add_parser("inbox", help="列出收件箱的一页邮件")
    show = actions.add_parser("show", help="打开收件箱中指定 ID 的邮件")
    show.add_argument("id", help="收件箱返回的邮件 ID")
    for command in (inbox, show):
        command.add_argument("--page", type=int, default=1, help="收件箱页码（默认 1）")


def inbox_link(page):
    return page.locator(".node_name .cnt:visible").filter(has_text=re.compile(r"^收件箱$"))


def state(page):
    if inbox_link(page).count():
        return "authenticated"
    if (page.locator("input[type=password]:visible").count()
            or page.get_by_text(re.compile("重新登录|邮箱账号登录")).filter(visible=True).count()):
        return "login_required"
    return "unverified"


def browser_tab(context):
    # The restored Webmail tab retains the school's session URL across CLI processes.
    candidates = [tab for tab in reversed(context.pages) if urlsplit(tab.url).hostname == HOST]
    for tab in candidates:
        if urlsplit(tab.url).path == APP_PATH:
            return tab
    if candidates:
        return candidates[0]
    return context.new_page()


def run(args, page):
    section, total, pages = inbox_page(page, args.page)
    rows = section.locator(".j-maillist tr.j-mail[mid]:visible")
    items = inbox_items(rows, total)
    if args.operation == "inbox":
        return {"items": items, "page": args.page, "pages": pages, "total": total}
    item = next((item for item in items if item["id"] == args.id), None)
    if item is None:
        raise QueryUnavailable("此页没有找到该邮件 ID，请重新查询收件箱并核对页码")
    return {"items": [read_message(page, section, item)]}


def inbox_page(page, number):
    inbox_link(page).click()
    section = page.locator("section.m-mail:visible")
    totals = section.locator(".mail-totals:visible")
    totals.wait_for()
    label = totals.inner_text()
    count = re.search(r"收件箱\s*[（(]\s*共\s*([\d,]+)\s*封", label)
    if not count:
        raise QueryUnavailable("未能核实收件箱和邮件总数")
    total = int(count[1].replace(",", ""))
    rows = section.locator(".j-maillist tr.j-mail[mid]:visible")
    pages = 1
    if total:
        rows.first.wait_for()
        pager = section.locator(".u-page:visible").first
        if not pager.count() and rows.count() != total:
            raise QueryUnavailable("收件箱分页范围未能核实")
        if pager.count():
            page_label = pager.locator(".u-page-btntext")
            current = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", page_label.inner_text())
            if not current:
                raise QueryUnavailable("收件箱页码未能核实")
            pages = int(current[2])
            if 1 <= number <= pages and number != int(current[1]):
                old_id = rows.first.get_attribute("mid")
                pager.locator("button.u-page-btn").click()
                target = f"{number}/{pages}"
                pager.get_by_text(target, exact=True).filter(visible=True).click()
                expect(page_label).to_have_text(target)
                expect(rows.first).not_to_have_attribute("mid", old_id)
                rows.first.wait_for()
    if not 1 <= number <= pages:
        raise QueryUnavailable(f"收件箱共有 {pages} 页")

    return section, total, pages


def inbox_items(rows, total):
    items = rows.evaluate_all("""rows => rows.map(row => ({
      id: row.getAttribute('mid'), title: row.querySelector('.subject')?.textContent.trim(),
      sender: row.querySelector('.j-fromto')?.getAttribute('data-email') || row.querySelector('.fromto')?.textContent.trim(),
      date: row.querySelector('.time [title]')?.title || row.querySelector('.time')?.textContent.trim(),
      unread: row.classList.contains('unread')
    }))""")
    if bool(items) != bool(total) or any(not item["id"] or item["title"] is None for item in items):
        raise QueryUnavailable("收件箱列表与页面信息不一致，请重新查询")
    return items


def read_message(page, section, item):
    mid = page.evaluate("id => CSS.escape(id)", item["id"])
    section.locator(f".j-maillist tr.j-mail[mid={mid}] .subject:visible").click()
    reader = page.locator("section.m-read:visible")
    expect(reader.locator("h3.subject")).to_have_text(item["title"])
    iframe = reader.locator("iframe.j-mail-content")
    iframe.wait_for()
    frame = iframe.element_handle().content_frame()
    frame.wait_for_url("https://mail.tongji.edu.cn/coremail/XT/jsp/viewMailHTML.jsp?*", wait_until="domcontentloaded")
    item["unread_before_open"] = item.pop("unread")
    return {**item, "body": frame.locator("body").inner_text()}
