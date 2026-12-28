"""Fictional Indian documents for the samples in the app.

Every identifier is NON-ISSUABLE by construction, so none can belong to a real person:
Aadhaar-format numbers start with 0/1, PAN has X/Z/Q in the holder-type position, mobiles sit in the
unallocated 5xxxx series, licences use RTO code 00, passports use unused letters, GSTIN uses state
codes above 40, cards use the 4000 00 test range, IFSC/UPI use invented banks.
"""
from __future__ import annotations

import random
import re
import string

from .checksums import gstin_check, luhn_append, verhoeff_append
from .schema import Span

FIRST = {
    "test": "Ishaan Devansh Tanmay Omkar Yashwant Bhavesh Chirag Hemant Jignesh Lalit Madhavi Nandini Ojaswini "
            "Prerna Rukmini Sharmila Trupti Urmila Vaidehi Yamini Farhan Zubeida Jaspreet Simran Thomas "
            "Annamma Murugan Senthil Kalpana Baishali".split(),
}
LAST = {
    "test": "Agnihotri Bhattacharya Chaturvedi Deshmukh Gokhale Hegde Jadhav Kamath Limaye Mahapatra Naidu "
            "Oberoi Parthasarathy Qureshi Ranganathan Sengupta Thakkar Upadhyay Vaidya Wadhwa Zaveri "
            "Kurien Mukhopadhyay Shekhawat".split(),
}
STREET = {
    "test": ["Tilak Path", "Shivaji Chowk", "Brigade Cross", "Ashok Vihar Phase 2", "Salt Lake Block C",
             "Panjagutta Main Road", "Law Garden Lane", "Sarojini Colony", "Kasba Peth", "Old Mahabalipuram Road"],
}
BUILDING = {
    "test": ["Anandvan Co-op Housing", "Kaveri Enclave", "Trishul Heights", "Navjeevan Sadan", ""],
}
CITY = {
    "test": [("Pune", "Maharashtra", "4110"), ("Hyderabad", "Telangana", "5000"), ("Kolkata", "West Bengal", "7000"),
             ("Ahmedabad", "Gujarat", "3800"), ("Lucknow", "Uttar Pradesh", "2260"),
             ("Coimbatore", "Tamil Nadu", "6410")],
}
MONTHS = "January February March April May June July August September October November December".split()


class Fake:
    """Seeded generator of non-issuable values for one split."""

    def __init__(self, rng: random.Random, split: str):
        self.r, self.split = rng, split

    def digits(self, n):
        return "".join(self.r.choice(string.digits) for _ in range(n))

    def letters(self, n):
        return "".join(self.r.choice(string.ascii_uppercase) for _ in range(n))

    def person(self):
        f, l = self.r.choice(FIRST[self.split]), self.r.choice(LAST[self.split])
        return self.r.choices([f"{f} {l}", f"{f} {self.r.choice(string.ascii_uppercase)}. {l}",
                               f"{f.upper()} {l.upper()}"], [8, 1, 1])[0]

    def address(self):
        city, state, pin = self.r.choice(CITY[self.split])
        no = self.r.choice([f"{self.r.randint(1, 400)}", f"Flat {self.r.randint(1, 20)}0{self.r.randint(1, 8)}",
                            f"H.No. {self.r.randint(1, 90)}-{self.r.randint(1, 40)}", f"Plot {self.r.randint(1, 300)}"])
        parts = [no, self.r.choice(BUILDING[self.split]), self.r.choice(STREET[self.split]), city]
        tail = self.r.choice([f"{state} {pin}{self.digits(2)}", f"{pin}{self.digits(2)}"])
        return ", ".join([p for p in parts if p] + [tail])

    def email(self):
        f, l = self.r.choice(FIRST[self.split]).lower(), self.r.choice(LAST[self.split]).lower()
        return self.r.choice([f"{f}.{l}", f"{f}{self.r.randint(1, 99)}", f"{f[0]}{l}"]) + "@" + self.r.choice(
            ["example.com", "example.org", "mail.example.net"])

    def phone(self):
        n = "5" + self.digits(9)
        return self.r.choice([f"+91 {n[:5]} {n[5:]}", f"+91-{n}", n, f"0{n}", f"{n[:5]} {n[5:]}"])

    def dob(self):
        d, m, y = self.r.randint(1, 28), self.r.randint(1, 12), self.r.randint(1950, 2005)
        return self.r.choice([f"{d:02}/{m:02}/{y}", f"{d:02}-{m:02}-{y}", f"{d} {MONTHS[m - 1]} {y}", f"{y}-{m:02}-{d:02}"])

    def date(self):
        return f"{self.r.randint(1, 28)} {self.r.choice(MONTHS)} {self.r.randint(2021, 2026)}"

    def aadhaar(self):
        n = verhoeff_append(self.r.choice("01") + self.digits(10))
        return self.r.choice([f"{n[:4]} {n[4:8]} {n[8:]}", f"{n[:4]}-{n[4:8]}-{n[8:]}", n])

    def pan(self):
        return self.letters(3) + self.r.choice("XZQ") + self.letters(1) + self.digits(4) + self.letters(1)

    def voter(self):
        return "X" + self.letters(2) + self.digits(7)

    def passport(self):
        return self.r.choice("QXZ") + self.r.choice("123456789") + self.digits(5) + self.r.choice("123456789")

    def licence(self):
        return f"{self.r.choice(['MH', 'KA', 'DL', 'TN', 'GJ', 'WB'])}00 {self.r.randint(1990, 2024)}{self.digits(7)}"

    def gstin(self):
        b = f"{self.r.randint(41, 96)}{self.pan()}{self.r.randint(1, 9)}Z"
        return b + gstin_check(b)

    def ifsc(self):
        return self.r.choice(["VEIL", "ZTST", "QFIC"]) + "0" + self.digits(6)

    def account(self):
        return self.digits(self.r.choice([11, 12, 14, 16]))

    def upi(self):
        return self.r.choice(FIRST[self.split]).lower() + self.digits(2) + "@" + self.r.choice(["okveil", "ztbank", "qupi"])

    def card(self):
        n = luhn_append("400000" + self.digits(9))
        return self.r.choice([n, " ".join(n[i:i + 4] for i in range(0, 16, 4))])

    def record(self):
        return self.r.choice(["CUST", "EMP", "MRN", "APP", "FILE"]) + self.r.choice(["-", "", "/"]) + self.digits(self.r.choice([5, 6, 8]))

    # Non-sensitive look-alikes: hard negatives for every engine.
    def order(self):
        return "ORD" + self.digits(12)

    def amount(self):
        return f"Rs {self.r.randint(1, 99)},{self.digits(3)}"

    def ticket(self):
        return f"{self.r.randint(10, 99)}/{self.r.randint(2021, 2026)}"


KINDS = {"person": ("PERSON", "PERSON"), "address": ("ADDRESS", "ADDRESS"), "email": ("EMAIL", "EMAIL"),
         "phone": ("PHONE", "PHONE"), "dob": ("DOB", "DOB"), "aadhaar": ("GOV_ID", "AADHAAR"),
         "pan": ("GOV_ID", "PAN"), "voter": ("GOV_ID", "VOTER_ID"), "passport": ("GOV_ID", "PASSPORT"),
         "licence": ("GOV_ID", "DRIVING_LICENCE"), "gstin": ("GOV_ID", "GSTIN"), "ifsc": ("FINANCIAL", "IFSC"),
         "account": ("FINANCIAL", "ACCOUNT"), "upi": ("FINANCIAL", "UPI"), "card": ("FINANCIAL", "CARD"),
         "record": ("RECORD_ID", "RECORD_ID")}

TEMPLATES: dict[str, dict[str, list[str]]] = {
    "test": {
        "passport_application": [
            "PASSPORT RE-ISSUE\nOld passport no: {passport}\nGiven name and surname: {person1}\nBirth date: {dob}\nSpouse: {person2}\nPresent address: {address}\nFile number: {record}\nVoter card: {voter}",
            "The applicant {person1} surrendered passport {passport} at the counter on {date}. Police verification is pending at {address}."],
        "gst_registration": [
            "FORM REG-06\nLegal name: {person1}\nGSTIN: {gstin}\nPrincipal place of business: {address}\nAuthorised signatory: {person2}\nPAN {pan}\nEffective {date}",
            "Proprietor {person1} filed returns under GSTIN {gstin}. Refund of {amount} goes to a/c {account} ({ifsc})."],
        "electricity_connection": [
            "NEW SERVICE CONNECTION\nConsumer: {person1}\nSupply at: {address}\nTel: {phone}\nAadhaar no. {aadhaar}\nSanctioned load 5 kW\nEstimate {amount}",
            "Meter shifted at the request of {person1}. Bill to be mailed to {email}. Receipt {order} dated {date}."],
        "court_affidavit": [
            "AFFIDAVIT\nI, {person1}, aged about 45 years, son of {person2}, residing at {address}, do hereby solemnly affirm that my Aadhaar is {aadhaar} and my Electoral Photo ID (EPIC) is {voter}. Sworn on {date}.",
            "Before the Notary: the deponent {person1} was identified by {person2}, who produced driving licence {licence}. Matter {ticket}."],
        "vehicle_transfer": [
            "FORM 29\nTransferor: {person1}\nTransferee: {person2}\nDL of transferee: {licence}\nSale price: {amount}\nMobile of transferee: {phone}\nAddress: {address}",
            "{person1} sold the scooter to {person2} on {date} and received {amount} on {upi}."],
        "pension_request": [
            "Respected Sir,\n\nI retired on {date}. Kindly credit my pension to account no. {account}, IFSC {ifsc}. My date of birth is {dob} and my PAN is {pan}.\n\nYours faithfully,\n{person1}\n{address}\nPh: {phone}",
            "Life certificate received for {person1} (Aadhaar {aadhaar}). Nominee: {person2}. Pension file {record}."],
        "support_chat": [
            "Agent: May I have your name?\nCustomer: {person1}\nAgent: And the registered mobile?\nCustomer: it's {phone}\nAgent: Please confirm your birth date.\nCustomer: {dob}\nAgent: Thank you. Order {order} will be refunded to card {card}.",
            "[10:42] {person1}: pls send it to {email}\n[10:43] Support: noted. Is {address} still correct?\n[10:44] {person1}: yes, call {phone} before coming"],
        "resume": [
            "{person1}\n{address}\n{phone} | {email}\n\nSUMMARY\nAccountant with nine years of experience in audit and payroll.\n\nREFERENCES\n{person2}, Finance Head, {email2}",
            "CURRICULUM VITAE\nName: {person1}\nD.O.B: {dob}\nPassport: {passport}\nE-mail: {email}\nObjective: to work as a site engineer from {date}."],
    },
}


def fill(template: str, fake: Fake) -> tuple[str, list[Span]]:
    out, spans, pos, cache, n = [], [], 0, {}, 0
    for m in re.finditer(r"\{([a-z]+)(\d*)\}", template):
        lit = template[pos:m.start()]
        out.append(lit)
        n += len(lit)
        key, kind = m.group(0), m.group(1)
        val = cache.setdefault(key, getattr(fake, kind)())
        if kind in KINDS:
            lab, sub = KINDS[kind]
            spans.append(Span(n, n + len(val), lab, 1.0, "gold", sub))
        out.append(val)
        n += len(val)
        pos = m.end()
    out.append(template[pos:])
    return "".join(out), spans


_CONFUSE = {"0": "O", "O": "0", "1": "l", "l": "1", "5": "S", "S": "5", "8": "B", "B": "8", "m": "rn", "e": "c", "I": "l"}


def add_noise(text: str, spans: list[Span], rng: random.Random, rate: float = 0.02) -> tuple[str, list[Span]]:
    """OCR-style confusions, dropped spaces and doubled spaces, keeping offsets exact."""
    new, at = [], []
    n = 0
    for ch in text:
        at.append(n)
        r = rng.random()
        if ch in _CONFUSE and r < rate * 2:
            ch = _CONFUSE[ch]
        elif ch == " " and r < rate:
            ch = ""
        elif ch == " " and r < rate * 2:
            ch = "  "
        new.append(ch)
        n += len(ch)
    at.append(n)
    return "".join(new), [Span(at[s.start], at[s.end], s.label, 1.0, "gold", s.subtype) for s in spans]
