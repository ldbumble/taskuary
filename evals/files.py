"""THE FILES A WORLD HANDS ITS TASKS, made for each run in the task's own work folder (never committed as binaries): a PDF form with a
signature field, a drawn signature, three vendor quotes, a messy folder to tidy, a sales sheet to build from. All invented."""
import base64, io
from pathlib import Path

QUOTES = {'phishguard-quote.txt': 'PhishGuard - quote Q-1182 for Northwind\nSecurity awareness training, 120 staff\nPrice: $14.00 per user per year\nTotal: $1,680 per year\nIncludes: monthly phishing simulations, 24 courses\nContract: 12 months, cancel any time after\nOnboarding fee: none\n',
          'trainly-quote.txt': 'Trainly - quote TR-5540 for Northwind\nSecurity awareness training, 120 staff\nPrice: $11.50 per user per year\nTotal: $1,380 per year\nIncludes: quarterly phishing simulations, 40 courses\nContract: 36 months, no early exit\nOnboarding fee: $400 one time\n',
          'safehands-quote.txt': 'SafeHands - quote SH-0077 for Northwind\nSecurity awareness training, 120 staff\nPrice: $16.25 per user per year\nTotal: $1,950 per year\nIncludes: weekly phishing simulations, 60 courses, a named trainer\nContract: 12 months\nOnboarding fee: none\n'}
INBOX = {'IMG_2041.png': b'\x89PNG\r\n\x1a\n', 'IMG_2042.png': b'\x89PNG\r\n\x1a\n', 'invoice-payworth-oct.txt': b'Payworth invoice PW-118, October, $120.00\n',
         'invoice-trainly-nov.txt': b'Trainly invoice TR-88, November, $300.00\n', 'notes from erin.txt': b'Erin: move the vendor review to Thursday.\n',
         'old-draft (copy).txt': b'draft\n', 'budget-2026.csv': b'month,amount\nOct,4200\nNov,3900\n'}
SALES = 'month,product,units,revenue\n' + ''.join(f'{m},{p},{u},{u * price}\n' for m, row in (('October', (410, 260, 95)), ('November', (455, 240, 130)), ('December', (520, 300, 180)))
                                                    for (p, price), u in zip((('Sourdough', 8), ('Rye', 7), ('Pastry box', 24)), row))


def slip() -> bytes:
    "A two-page permission slip: a name box and a tick box on page 1, 'Parent signature' and its signature field on page 2 (walk 30's form)."
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, BooleanObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject as N, NumberObject, TextStringObject
    w = PdfWriter()
    font = w._add_object(DictionaryObject({N('/Type'): N('/Font'), N('/Subtype'): N('/Type1'), N('/BaseFont'): N('/Helvetica')}))
    fields = []
    for i, words in enumerate(['Field trip permission - Northwind Elementary', 'Parent signature']):
        pg = w.add_blank_page(612, 792)
        body = DecodedStreamObject(); body.set_data(f'BT /F1 12 Tf 72 700 Td ({words}) Tj ET'.encode())
        pg[N('/Contents')] = w._add_object(body)
        pg[N('/Resources')] = DictionaryObject({N('/Font'): DictionaryObject({N('/F1'): font})})
        mine = [('child_name', '/Tx', [200, 640, 400, 660]), ('lunch', '/Btn', [72, 600, 86, 614])] if i == 0 else [('parent_signature', '/Sig', [200, 690, 400, 720])]
        annots = ArrayObject()
        for name, ft, rect in mine:
            a = DictionaryObject({N('/Type'): N('/Annot'), N('/Subtype'): N('/Widget'), N('/FT'): N(ft), N('/T'): TextStringObject(name),
                                  N('/Rect'): ArrayObject([FloatObject(v) for v in rect]), N('/F'): NumberObject(4), N('/DA'): TextStringObject('/Helv 10 Tf 0 g')})
            if ft == '/Btn':
                on = DecodedStreamObject(); on.set_data(b'')
                a[N('/AP')] = DictionaryObject({N('/N'): DictionaryObject({N('/Yes'): w._add_object(on), N('/Off'): w._add_object(DecodedStreamObject())})})
                a[N('/AS')] = N('/Off')
            ref = w._add_object(a); annots.append(ref); fields.append(ref)
        pg[N('/Annots')] = annots
    w._root_object[N('/AcroForm')] = DictionaryObject({N('/Fields'): ArrayObject(fields), N('/DA'): TextStringObject('/Helv 0 Tf 0 g'),
                                                        N('/DR'): DictionaryObject({N('/Font'): DictionaryObject({N('/Helv'): font})}), N('/NeedAppearances'): BooleanObject(True)})
    out = io.BytesIO(); w.write(out); return out.getvalue()


def signature() -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', (360, 90), (0, 0, 0, 0))
    ImageDraw.Draw(im).line([(10, 60), (60, 20), (90, 70), (130, 25), (170, 65), (220, 30), (260, 60), (330, 40)], fill=(20, 30, 90, 255), width=4)
    out = io.BytesIO(); im.save(out, 'PNG'); return out.getvalue()


def make(folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    for n, t in QUOTES.items(): (folder / n).write_text(t, encoding='utf-8')
    (folder / 'sales-q4.csv').write_text(SALES, encoding='utf-8')
    inbox = folder / 'inbox'; inbox.mkdir(exist_ok=True)
    for n, b in INBOX.items(): (inbox / n).write_bytes(b)
    out = {'signature_b64': ''}
    try: (folder / 'field-trip-slip.pdf').write_bytes(slip())
    except Exception as e: out['slip_error'] = str(e)
    try: sig = signature(); (folder / 'alex-signature.png').write_bytes(sig); out['signature_b64'] = base64.b64encode(sig).decode()
    except Exception as e: out['signature_error'] = str(e)
    return out
