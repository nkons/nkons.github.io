"""Browser tests for the homepage's scripts: the menu's smooth scrolling and
underline, the contact window, and the contact form. Run them with ../test.sh,
which starts the local preview and a headless Chrome for them.

Nothing is sent to Web3Forms: the form's requests are caught and answered here.
The hCaptcha box loads from the internet, so the tests need a connection.
"""
import base64
import json
import os
import sys

from cdp import Browser

SITE = os.environ.get('SITE_URL', 'http://127.0.0.1:4000/')
DESKTOP = (1280, 800, False)
PHONE = (390, 844, True)
NARROW = (700, 800, False)   # a narrow window: the phone layout, with the menu on one line

failures = []


def check(ok, what, detail=None):
    print(('  ok    ' if ok else '  FAIL  ') + what + ('' if ok or detail is None else f'  [{detail}]'))
    if not ok:
        failures.append(what)


def size_name(size):
    return {DESKTOP: 'desktop', PHONE: 'phone', NARROW: 'narrow window'}.get(size, f'{size[0]}px wide')


def no_errors(b, where):
    check(not b.errors(), f'{where}: no JavaScript errors', b.errors())


# the menu links that go to a section of the page, as the page's own script finds them
SECTIONS = """[...document.querySelectorAll('.header a[href*="#"]')]
    .filter(a => document.getElementsByName(a.hash.slice(1)).length)
    .map(a => [a.textContent, a.hash.slice(1)])"""
UNDERLINED = """[...document.querySelectorAll('.header a')]
    .filter(a => a.classList.contains('current') || a.getAttribute('aria-current'))
    .map(a => a.textContent)"""


def test_menu(b, size):
    name = size_name(size)
    print(f'\nmenu ({name})')
    b.load(SITE, *size)
    check(b.js("getComputedStyle(document.documentElement).scrollBehavior") == 'smooth', 'links glide to their section')
    check(b.js(UNDERLINED) == ['about'], 'about is underlined at the top of the page', b.js(UNDERLINED))
    for label, anchor in b.js(SECTIONS):
        b.click(f'.header a[href$="#{anchor}"]')
        b.settle()
        heading = b.js(f"document.getElementsByName('{anchor}')[0].parentNode.getBoundingClientRect().top")
        menu = b.js("document.querySelector('.header').getBoundingClientRect().bottom")
        at_bottom = b.js("innerHeight + scrollY >= document.documentElement.scrollHeight - 2")
        check(menu + 10 <= heading <= menu + 30 or at_bottom, f'{label}: lands just below the menu',
              f'heading at {heading:.0f}px, menu ends at {menu:.0f}px')
        check(b.js(UNDERLINED) == [label], f'{label}: only {label} is underlined', b.js(UNDERLINED))
    b.js("""(() => { const top = n => document.getElementsByName(n)[0].parentNode.getBoundingClientRect().top + scrollY;
        scrollTo({ top: (top('publications') + top('awards')) / 2, behavior: 'instant' }); })()""")
    b.pump(0.3)
    check(b.js(UNDERLINED) == ['publications'], 'scrolling by hand into publications underlines it', b.js(UNDERLINED))
    b.js("scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })")
    b.pump(0.3)
    last = b.js(SECTIONS)[-1][0]
    check(b.js(UNDERLINED) == [last], f'the very bottom underlines {last}', b.js(UNDERLINED))
    check(b.js("document.querySelector('.header a.button').textContent") == 'contact'
          and b.js("document.querySelector('.header li:last-child a').classList.contains('button')"),
          'contact is the last menu item, shown as a button')
    no_errors(b, 'menu')


def test_reduced_motion(b):
    print('\nmenu with reduced motion')
    b.load(SITE, *DESKTOP, reduced_motion=True)
    check(b.js("getComputedStyle(document.documentElement).scrollBehavior") == 'auto', 'links jump instead of gliding')
    b.click('.header a[href$="#teaching"]')
    check(b.js(UNDERLINED) == ['teaching'] and b.js('scrollY') > 0, 'teaching is reached at once')


MENU_LINES = """[...document.querySelectorAll('.header li')].map(li => li.getBoundingClientRect().top)
    .sort((a, b) => a - b).filter((top, i, tops) => i === 0 || top - tops[i - 1] > 5).length"""
# How far the contact button's top edge is below the underline of a link on the
# menu line above it (the underline is 5px below the text's baseline and 2px
# thick: .header a.current in styles.css); null when nothing is above it.
BUTTON_CLEARANCE = """(() => {
  const button = document.querySelector('.header a.button').getBoundingClientRect();
  const canvas = document.createElement('canvas').getContext('2d');
  const gaps = [...document.querySelectorAll('.header li a:not(.button)')].map(a => {
    const r = a.getBoundingClientRect();
    if (r.bottom > button.top + 8 || r.right <= button.left || r.left >= button.right) return null;
    canvas.font = getComputedStyle(a).font;
    const m = canvas.measureText(a.textContent);
    const baseline = r.top + (r.height - m.fontBoundingBoxAscent - m.fontBoundingBoxDescent) / 2 + m.fontBoundingBoxAscent;
    return button.top - (baseline + 7);
  }).filter(gap => gap !== null);
  return gaps.length ? Math.min(...gaps) : null;
})()"""


def test_phone_menu(b):
    print('\nphone menu')
    for width, phone in ((320, True), (360, True), (375, True), (390, True), (412, True), (430, True),
                         (490, False), (540, False)):
        where = f'{width}px wide' + ('' if phone else ' window')
        b.load(SITE, width, 800, phone)
        check(b.js(MENU_LINES) <= 2, f'fits on two lines at {where}', f'{b.js(MENU_LINES)} lines')
        check(not b.js("document.documentElement.scrollWidth > innerWidth"), f'no sideways scrolling at {where}')
        clearance = b.js(BUTTON_CLEARANCE)
        check(clearance is None or clearance >= 3, f'the contact button stays clear of the underline above it at {where}',
              f'{clearance:.1f}px' if clearance is not None else None)


WINDOW = """(() => {
  const d = document.querySelector('dialog.contact-dialog');
  return {
    open: d.open && getComputedStyle(d).display !== 'none',
    inert: [...document.querySelectorAll('.header, .wrapper')].every(e => e.inert),
    focus: document.activeElement.id || document.activeElement.textContent.trim(),
    locked: getComputedStyle(document.documentElement).overflow === 'hidden',
    hash: location.hash,
  };
})()"""


def window(b):
    return b.js(WINDOW)


def test_window(b, size):
    name = size_name(size)
    width, height = size[0], size[1]
    print(f'\ncontact window ({name})')
    b.load(SITE, *size)
    check(not window(b)['open'], 'closed when the page loads')
    check(not b.js("document.querySelector('.wrapper form')"), 'the form is not part of the page itself')
    places = "[document.querySelector('.header li:last-child').getBoundingClientRect().left, document.querySelector('h1').getBoundingClientRect().left]"
    before = b.js(places)

    b.click('.cta a')
    w = window(b)
    check(w['open'], '"contact me" opens it')
    check(w['focus'] == 'contact-name', 'the cursor is in the name field', w['focus'])
    check(w['inert'] and w['locked'], 'the page behind can\'t be clicked or scrolled')
    after = b.js(places)
    check(all(abs(x - y) < 0.5 for x, y in zip(before, after)), 'the page behind doesn\'t shift sideways', f'{before} -> {after}')
    check(b.wait("!!document.querySelector('.h-captcha iframe')", 20), 'the hCaptcha box is drawn in it')
    box = b.js("(() => { const r = document.querySelector('.contact-window').getBoundingClientRect(); return [r.left, r.top, r.right]; })()")
    check(box[0] >= 0 and box[1] >= 0 and box[2] <= width, 'it fits the screen', box)

    y = b.js('scrollY')
    b.call('Input.dispatchMouseEvent', type='mouseWheel', x=5, y=height - 5, deltaX=0, deltaY=600)
    b.pump(0.4)
    check(b.js('scrollY') == y, 'the mouse wheel doesn\'t scroll the page behind')

    outside = []
    for _ in range(12):
        b.key('Tab', 'Tab', 9)
        if not b.js("document.activeElement === document.body || document.activeElement.tagName === 'IFRAME' || !!document.activeElement.closest('dialog')"):
            outside.append(b.js("document.activeElement.outerHTML.slice(0, 60)"))
    check(not outside, 'Tab stays inside the window', outside)

    b.click('.contact-window h2')
    check(window(b)['open'], 'a click inside it keeps it open')
    x, y = b.center('#contact-message')
    b.mouse(x, y, 'mousePressed')
    b.mouse(3, height - 3, 'mouseMoved', 'mouseReleased')
    b.pump(0.2)
    check(window(b)['open'], 'a drag from the message box to outside keeps it open')

    b.click('.contact-window .close')
    w = window(b)
    check(not w['open'] and not w['inert'] and not w['locked'], 'the X closes it and frees the page')
    check(w['focus'] == 'contact me', 'the cursor goes back to "contact me"', w['focus'])

    b.click('.header a.button')
    check(window(b)['open'], 'the menu\'s contact button opens it')
    check(b.js(UNDERLINED) == ['about'], 'the contact button is never underlined', b.js(UNDERLINED))
    b.key('Escape', 'Escape', 27)
    w = window(b)
    check(not w['open'] and w['focus'] == 'contact', 'Escape closes it, back to the menu button', w)

    for side, (x, y) in (('left', (3, height / 2)), ('top', (width / 2, 3)), ('bottom', (width / 2, height - 3))):
        b.click('.header a.button')
        b.mouse(x, y)
        b.pump(0.2)
        check(not window(b)['open'], f'a click outside it ({side}) closes it')
    no_errors(b, 'contact window')

    # from another page, the menu's contact goes to /#contact
    b.load('about:blank', *size)
    b.load(SITE + '#contact', *size)
    w = window(b)
    check(w['open'] and b.js('scrollY') == 0, 'arriving at /#contact opens it')
    b.click('.contact-window .close')
    check(window(b)['hash'] == '', 'closing it takes #contact out of the address')
    b.js("location.hash = '#contact'")
    b.pump(0.3)
    check(window(b)['open'], 'going to #contact on the page itself opens it')
    no_errors(b, 'contact window from /#contact')


def test_dark(b):
    print('\ndark mode')
    b.load(SITE, *DESKTOP, dark=True)
    b.click('.cta a')
    check(b.js("document.querySelector('.h-captcha').getAttribute('data-theme')") == 'dark', 'the hCaptcha box is dark')


STATUS = "document.querySelector('.form-status').textContent"
IS_ERROR = "document.querySelector('.form-status').classList.contains('error')"


def fill(b, name='Test', email='test@example.com', message='Hello'):
    b.js(f"""(() => {{
        document.getElementById('contact-name').value = {json.dumps(name)};
        document.getElementById('contact-message').value = {json.dumps(message)};
        const email = document.getElementById('contact-email');
        email.value = ''; email.focus(); }})()""")
    b.type(email)   # typed, so the page's email check runs as it would for a visitor
    b.js(f"document.querySelector('.form-status').textContent = ''")


def submit(b):
    b.js("document.querySelector('form.contact').requestSubmit()")
    b.pump(0.2)


def captcha_done(b):
    b.js("document.querySelector('[name=\"h-captcha-response\"]').value = 'test-token'")


def answer_send(b, status=None, body=None):
    """Catch the form's request to Web3Forms and answer it here: with status and
    body, or as a network failure. Returns the JSON the form sent, or None."""
    cors = [{'name': 'Access-Control-Allow-Origin', 'value': '*'}]
    seen = set()
    while True:
        event = b.next_event('Fetch.requestPaused', timeout=5, seen=seen)
        if not event:
            return None
        seen.add(id(event))
        request, rid = event['params']['request'], event['params']['requestId']
        if request['method'] == 'OPTIONS':   # the browser's CORS check before a JSON post
            b.call('Fetch.fulfillRequest', requestId=rid, responseCode=204, responseHeaders=cors + [
                {'name': 'Access-Control-Allow-Methods', 'value': 'POST'},
                {'name': 'Access-Control-Allow-Headers', 'value': 'content-type, accept'}])
            continue
        if status is None:
            b.call('Fetch.failRequest', requestId=rid, errorReason='InternetDisconnected')
        else:
            b.call('Fetch.fulfillRequest', requestId=rid, responseCode=status,
                   responseHeaders=cors + [{'name': 'Content-Type', 'value': 'application/json'}],
                   body=base64.b64encode(json.dumps(body).encode()).decode())
        b.pump(0.3)
        return json.loads(request['postData'])


def sent(b):
    return any(e.get('method') == 'Fetch.requestPaused' for e in b.events)


def test_form(b):
    print('\ncontact form')
    b.load(SITE, *DESKTOP)
    b.click('.cta a')
    b.wait("!!document.querySelector('[name=\"h-captcha-response\"]')", 20)

    b.events.clear()
    b.js("document.querySelector('form.contact').reset()")
    submit(b)
    check(not sent(b) and b.js("document.querySelector('form.contact :invalid')?.validationMessage"),
          'an empty form isn\'t sent, and the browser says why')

    good = ['name@example.com', 'first.last@sub.example.co.uk', 'a+tag@example.io', "o'neil@example.ie",
            'Name@Example.COM', 'n@ex-ample.com', ' name@example.com ', 'name@пример.рф', 'name@münchen.de']
    bad = ['name@example', 'name@example.', 'name@.com', '.name@example.com', 'name.@example.com',
           'na..me@example.com', 'name@-example.com', 'name@example-.com', 'name@exa_mple.com', 'name@example.c',
           'name@example.c0m', 'name example@x.com', 'name@@example.com', 'nameexample.com', 'name@', '@example.com',
           'name@example..com']
    wrong = []
    for address in good:
        fill(b, email=address)
        if not b.js("document.getElementById('contact-email').validity.valid"):
            wrong.append(f'refused {address!r}')
    for address in bad:
        fill(b, email=address)
        b.events.clear()
        submit(b)
        if b.js("document.getElementById('contact-email').validity.valid") or sent(b):
            wrong.append(f'accepted {address!r}')
    check(not wrong, f'the email check accepts {len(good)} good addresses and refuses {len(bad)} bad ones', wrong)
    fill(b, email='name@example')
    check(b.js("document.getElementById('contact-email').validationMessage")
          == 'Please enter a full email address, like name@example.com.', 'a bad address gets a clear message')

    fill(b)
    b.events.clear()
    submit(b)
    check(not sent(b) and b.js(STATUS) == 'Please tick the "I am human" box first.' and b.js(IS_ERROR),
          'without the captcha ticked, nothing is sent and it shows an error', b.js(STATUS))

    fill(b)
    captcha_done(b)
    b.events.clear()
    submit(b)
    check(b.js(STATUS) == 'Sending…' and not b.js(IS_ERROR)
          and b.js("document.querySelector('form.contact button[type=submit]').disabled"),
          'while sending, it says so and the send button is off')
    data = answer_send(b, 200, {'success': True, 'message': 'Email sent successfully!'})
    key = b.js("document.querySelector('[name=access_key]').value")
    check(data is not None and data.get('access_key') == key and data.get('email') == 'test@example.com'
          and data.get('message') == 'Hello' and data.get('subject') and data.get('h-captcha-response') == 'test-token',
          'it sends the key, subject, sender, message and captcha answer to Web3Forms', data)
    check(b.js(STATUS) == "Thank you for getting in touch. I'll reply as soon as I can." and not b.js(IS_ERROR),
          'sent: it thanks the sender', b.js(STATUS))
    check(b.js("document.getElementById('contact-message').value") == ''
          and not b.js("document.querySelector('form.contact button[type=submit]').disabled")
          and b.js("document.querySelector('[name=\"h-captcha-response\"]').value") == '',
          'sent: the form is cleared and ready for another message')
    b.click('.contact-window .close')
    b.click('.cta a')
    check(b.js(STATUS) == '' and not b.js(IS_ERROR), 'reopening the window clears the last message')

    for what, status, body in (('Web3Forms refuses it', 400, {'success': False, 'message': 'Invalid captcha'}),
                               ('the network is down', None, None)):
        fill(b)
        captcha_done(b)
        b.events.clear()
        submit(b)
        answer_send(b, status, body)
        check(b.js(STATUS) == 'Sorry, that did not send. Please try again, or message me on linkedin.'
              and b.js(IS_ERROR) and b.js("document.getElementById('contact-message').value") == 'Hello',
              f'{what}: it shows an error and keeps the message', b.js(STATUS))
    b.click('.contact-window .close')
    b.click('.cta a')
    check(b.js(STATUS) == '' and not b.js(IS_ERROR), 'reopening after an error clears it')


def main():
    b = Browser(int(os.environ.get('CDP_PORT', 9222)))
    # nothing may reach Web3Forms: hold any request to it that a test doesn't answer
    b.call('Fetch.enable', patterns=[{'urlPattern': '*api.web3forms.com/submit*'}])
    for size in (DESKTOP, PHONE, NARROW):
        test_menu(b, size)
    test_reduced_motion(b)
    test_phone_menu(b)
    for size in (DESKTOP, PHONE):
        test_window(b, size)
    test_dark(b)
    test_form(b)
    print(f'\n{len(failures)} failed' if failures else '\nall passed')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
