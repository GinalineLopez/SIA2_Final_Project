# Utilities Features: URL Shortening, SMS/Email, Fake Data Generation

import base64
import csv
import imaplib
import json
import random
import re
import smtplib
import sqlite3
import urllib.parse
import urllib.request
import urllib.error
from datetime import date, datetime, timedelta
from email import message_from_bytes
from email.header import decode_header, make_header
from email.message import EmailMessage

try:
    import config  # dito nakalagay ang Gmail App Password at SMS API key
except ImportError:
    config = None

DB_FILE = "database.db"

# Ang 10 fields na mapipili sa Fake Data Generation
FAKE_FIELDS = [
    "Full Name", "Email", "Phone", "Address", "Birthdate",
    "Age", "Gender", "Username", "Company", "Job Title",
]

MALE_NAMES = ["Juan", "Mark", "Carlo", "Miguel", "Paolo", "Jose", "Rafael", "Daniel"]
FEMALE_NAMES = ["Maria", "Angela", "Bianca", "Trisha", "Amber", "Sofia", "Kristine", "Jasmine"]
LAST_NAMES = ["Castillo", "Santos", "Reyes", "Cruz", "Garcia", "Bautista", "Mendoza", "Lopez"]
STREETS = ["Rizal St.", "Mabini St.", "Bonifacio Ave.", "Luna St.", "Quezon Ave.", "Aguinaldo St."]
CITIES = ["Quezon City", "Manila", "Makati", "Pasig", "Cebu City", "Davao City", "Baguio City"]
COMPANIES = ["Mabuhay Tech", "Luzon Foods Inc.", "Pearl Digital", "Island Logistics", "Sampaguita Labs"]
JOBS = ["Software Developer", "Accountant", "Teacher", "Nurse", "Graphic Designer", "Sales Associate"]
EMAIL_DOMAINS = ["gmail.com", "yahoo.com", "email.com"]


def get_setting(name):
    """Kunin ang value mula sa config.py (blangko kung wala)."""
    return getattr(config, name, "") if config else ""


def normalize_phone(number):
    """Gawing 09XXXXXXXXX ang kahit anong anyo ng PH number (+639..., 639..., 9...)."""
    digits = re.sub(r"\D", "", str(number or ""))
    if len(digits) == 12 and digits.startswith("639"):
        return "0" + digits[2:]
    if len(digits) == 10 and digits.startswith("9"):
        return "0" + digits
    return digits or str(number or "")


def _local_time(value):
    """ISO time ng TextBee (UTC) -> oras sa computer mo, 'YYYY-MM-DD HH:MM'."""
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if moment.tzinfo:
            moment = moment.astimezone()
        return moment.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return datetime.now().strftime("%Y-%m-%d %H:%M")


class UtilitiesSystem:
    def __init__(self):
        self._init_tables()

    # Database (para sa SMS log at Fake Data storage)
    def _connect(self):
        return sqlite3.connect(DB_FILE)

    def _init_tables(self):
        conn = self._connect()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sms_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                direction TEXT,
                number TEXT,
                message TEXT,
                created_at TEXT
            )
        """)
        # external_id = ID ng message sa TextBee (para hindi madoble ang replies)
        columns = [row[1] for row in conn.execute("PRAGMA table_info(sms_log)")]
        if "external_id" not in columns:
            conn.execute("ALTER TABLE sms_log ADD COLUMN external_id TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_sms_external ON sms_log(external_id) "
            "WHERE external_id IS NOT NULL"
        )
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fake_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                created_at TEXT
            )
        """)
        conn.commit()
        conn.close()


    # 3B.1 URL SHORTENING
    def urlShortener(self, long_url):
        long_url = long_url.strip()
        if not long_url:
            raise ValueError("Please enter the original URL first.")
        if not long_url.startswith(("http://", "https://")):
            long_url = "https://" + long_url

        encoded = urllib.parse.quote(long_url, safe="")
        services = [
            "https://tinyurl.com/api-create.php?url=" + encoded,
            "https://is.gd/create.php?format=simple&url=" + encoded,
        ]

        last_error = "Unknown error"
        for api_url in services:
            try:
                request = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(request, timeout=10) as response:
                    short_url = response.read().decode().strip()
                if short_url.startswith("http"):
                    return short_url
                last_error = short_url
            except Exception as error:
                last_error = str(error)

        raise ConnectionError("Could not shorten the link. Check your internet. (" + last_error + ")")

    # 3B.2 SMS (Send at Reply)
    def sendSMS(self, phone, message, direction="Sent"):
        phone = phone.strip().replace(" ", "").replace("-", "")
        if not re.fullmatch(r"^(09|\+?639)\d{9}$", phone):
            raise ValueError("Invalid PH mobile number (use 09XXXXXXXXX or +639XXXXXXXXX)")
        if not message.strip():
            raise ValueError("Message is empty.")

        # SMS_PROVIDER sa config.py: "textbee", "philsms", "twilio" (free trial), "demo" (walang totoong SMS), o "semaphore"
        provider = (get_setting("SMS_PROVIDER") or "semaphore").lower()
        if provider == "textbee":
            result = self._send_textbee(phone, message)
        elif provider == "philsms":
            result = self._send_philsms(phone, message)
        elif provider == "twilio":
            result = self._send_twilio(phone, message)
        elif provider == "demo":
            result = "Demo mode: no real SMS was sent."
        else:
            result = self._send_semaphore(phone, message)

        self._log_sms(direction, phone, message)
        return result

    def _send_semaphore(self, phone, message):
        api_key = get_setting("SEMAPHORE_API_KEY")
        if not api_key:
            raise RuntimeError("SMS API key is not set in config.py")

        data = urllib.parse.urlencode({"apikey": api_key, "number": phone, "message": message}).encode()
        headers = {"User-Agent": "Mozilla/5.0"}
        request = urllib.request.Request(
            "https://api.semaphore.co/api/v4/messages",
            data=data,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                result = response.read().decode()
        except urllib.error.HTTPError as e:
            server_reply = e.read().decode("utf-8", errors="replace")
            print("=== SEMAPHORE 403 DETAIL ===")
            print("Status:", e.code)
            print("Server Reply:", server_reply)
            raise RuntimeError(f"HTTP {e.code}: {server_reply}")

        return result

    def _send_textbee(self, phone, message):
        """TextBee: ang Android phone mo ang nagpapadala ng SMS (gamit ang load/plan ng SIM mo)."""
        api_key = get_setting("TEXTBEE_API_KEY")
        device_id = get_setting("TEXTBEE_DEVICE_ID")  # optional
        if not api_key:
            raise RuntimeError("TextBee key is not set in config.py (TEXTBEE_API_KEY)")

        # International format: 09XXXXXXXXX -> +639XXXXXXXXX
        if phone.startswith("09"):
            phone = "+63" + phone[1:]
        elif phone.startswith("63"):
            phone = "+" + phone

        body = {"recipients": [phone], "message": message}
        if device_id:
            body["deviceId"] = device_id
        request = urllib.request.Request(
            "https://api.textbee.dev/api/v1/gateway/send-sms",
            data=json.dumps(body).encode(),
            headers={
                "x-api-key": api_key,
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.read().decode()
        except urllib.error.HTTPError as e:
            server_reply = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"TextBee HTTP {e.code}: {server_reply}")

    def _send_philsms(self, phone, message):
        """PhilSMS (Philippine gateway). Kailangan ng API token mula sa app.philsms.com."""
        token = get_setting("PHILSMS_API_TOKEN")
        sender_id = get_setting("PHILSMS_SENDER_ID") or "PhilSMS"
        if not token:
            raise RuntimeError("PhilSMS token is not set in config.py (PHILSMS_API_TOKEN)")

        # PhilSMS needs country code: 09XXXXXXXXX -> 639XXXXXXXXX
        if phone.startswith("09"):
            phone = "63" + phone[1:]
        elif phone.startswith("+"):
            phone = phone[1:]

        payload = json.dumps({
            "recipient": phone,
            "sender_id": sender_id,
            "type": "plain",
            "message": message,
        }).encode()
        request = urllib.request.Request(
            "https://app.philsms.com/api/v3/sms/send",
            data=payload,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                result = response.read().decode()
        except urllib.error.HTTPError as e:
            server_reply = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"PhilSMS HTTP {e.code}: {server_reply}")

        # PhilSMS can answer HTTP 200 with {"status": "error", "message": "..."}
        try:
            reply = json.loads(result)
            if reply.get("status") == "error":
                raise RuntimeError("PhilSMS: " + str(reply.get("message")))
        except ValueError:
            pass
        return result

    def _send_twilio(self, phone, message):
        """Twilio free trial (walang bayad, pero verified numbers lang ang matatanggap)."""
        sid = get_setting("TWILIO_ACCOUNT_SID")
        token = get_setting("TWILIO_AUTH_TOKEN")
        sender = get_setting("TWILIO_FROM_NUMBER")
        if not (sid and token and sender):
            raise RuntimeError("Twilio is not set up in config.py (SID, token, from number)")

        # Twilio needs international format: 09XXXXXXXXX -> +639XXXXXXXXX
        if phone.startswith("09"):
            phone = "+63" + phone[1:]
        elif phone.startswith("63"):
            phone = "+" + phone

        data = urllib.parse.urlencode({"To": phone, "From": sender, "Body": message}).encode()
        request = urllib.request.Request(
            "https://api.twilio.com/2010-04-01/Accounts/" + sid + "/Messages.json", data=data
        )
        login = base64.b64encode((sid + ":" + token).encode()).decode()
        request.add_header("Authorization", "Basic " + login)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.read().decode()
        except urllib.error.HTTPError as e:
            server_reply = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Twilio HTTP {e.code}: {server_reply}")

    def replySMS(self, phone, message):
        return self.sendSMS(phone, message, direction="Reply")

    def _log_sms(self, direction, phone, message, created_at=None, external_id=None):
        conn = self._connect()
        cursor = conn.execute(
            "INSERT OR IGNORE INTO sms_log (direction, number, message, created_at, external_id) "
            "VALUES (?, ?, ?, ?, ?)",
            (direction, normalize_phone(phone), message,
             created_at or datetime.now().strftime("%Y-%m-%d %H:%M"), external_id),
        )
        conn.commit()
        added = cursor.rowcount
        conn.close()
        return added

    def supportsReplies(self):
        """Ang pagtanggap ng replies ay gumagana lang sa TextBee."""
        return (get_setting("SMS_PROVIDER") or "").lower() == "textbee"

    def syncReceivedSMS(self):
        """Kunin ang mga natanggap na SMS mula sa TextBee at i-save sa sms_log.
        Ibinabalik ang bilang ng BAGONG messages."""
        if not self.supportsReplies():
            return 0
        api_key = get_setting("TEXTBEE_API_KEY")
        if not api_key:
            raise RuntimeError("TextBee key is not set in config.py (TEXTBEE_API_KEY)")
        device_id = get_setting("TEXTBEE_DEVICE_ID")

        new_count = 0
        page = 1
        while page <= 5:  # hanggang 500 pinakabagong received messages
            query = {"direction": "received", "limit": 100, "page": page}
            if device_id:
                query["deviceIds"] = device_id
            request = urllib.request.Request(
                "https://api.textbee.dev/api/v1/gateway/messages?" + urllib.parse.urlencode(query),
                headers={"x-api-key": api_key, "User-Agent": "Mozilla/5.0"},
            )
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    payload = json.loads(response.read().decode())
            except urllib.error.HTTPError as e:
                server_reply = e.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"TextBee HTTP {e.code}: {server_reply}")

            items = payload.get("data", []) if isinstance(payload, dict) else payload
            for item in items or []:
                number = item.get("sender") or item.get("contactNumber")
                text = item.get("message")
                if not number or not text:
                    continue
                when = _local_time(item.get("receivedAt") or item.get("createdAt"))
                new_count += self._log_sms("Received", number, text, when, "textbee:" + str(item.get("_id")))

            meta = payload.get("meta", {}) if isinstance(payload, dict) else {}
            if not items or page >= (meta.get("totalPages") or 1):
                break
            page += 1
        return new_count

    def getConversations(self):
        """Isang row bawat number: (number, last_message, last_time, received_count, last_direction),
        pinakabagong usapan muna."""
        conn = self._connect()
        rows = conn.execute(
            "SELECT direction, number, message, created_at FROM sms_log ORDER BY created_at, id"
        ).fetchall()
        conn.close()

        chats = {}
        for order, (direction, number, message, created_at) in enumerate(rows):
            key = normalize_phone(number)
            chat = chats.setdefault(key, {"received": 0})
            chat.update(message=message, time=created_at, direction=direction, order=order)
            if direction == "Received":
                chat["received"] += 1

        ordered = sorted(chats.items(), key=lambda item: item[1]["order"], reverse=True)
        return [(key, c["message"], c["time"], c["received"], c["direction"]) for key, c in ordered]

    def getConversation(self, number):
        """Lahat ng messages sa isang number, pinakaluma muna: [(direction, message, time)]."""
        key = normalize_phone(number)
        conn = self._connect()
        rows = conn.execute(
            "SELECT direction, number, message, created_at FROM sms_log ORDER BY created_at, id"
        ).fetchall()
        conn.close()
        return [(d, m, t) for d, n, m, t in rows if normalize_phone(n) == key]

    def getSmsLog(self):
        """Ibinabalik ang (id, direction, number, message, created_at), pinakabago muna."""
        conn = self._connect()
        rows = conn.execute(
            "SELECT id, direction, number, message, created_at FROM sms_log ORDER BY id DESC"
        ).fetchall()
        conn.close()
        return rows

    # 3B.2 EMAIL (Send at Receive)
    def sendEmail(self, to_email, subject, body):
        sender = get_setting("GMAIL_ADDRESS")
        app_password = get_setting("GMAIL_APP_PASSWORD")
        if not sender or not app_password:
            raise RuntimeError("Gmail is not set up in config.py")
        if not to_email.strip():
            raise ValueError("Enter the recipient's email.")

        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to_email.strip()
        msg["Subject"] = subject or "(no subject)"
        msg.set_content(body)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
            server.login(sender, app_password.replace(" ", ""))
            server.send_message(msg)

    def receiveEmails(self, limit=10):
        """Basahin ang pinakabagong emails sa inbox ng Gmail (IMAP)."""
        sender = get_setting("GMAIL_ADDRESS")
        app_password = get_setting("GMAIL_APP_PASSWORD")
        if not sender or not app_password:
            raise RuntimeError("Gmail is not set up in config.py")

        mail = imaplib.IMAP4_SSL("imap.gmail.com", timeout=15)
        try:
            mail.login(sender, app_password.replace(" ", ""))
            mail.select("INBOX", readonly=True)
            status, data = mail.search(None, "ALL")
            ids = data[0].split()[-limit:]

            emails = []
            for num in reversed(ids):  # pinakabago muna
                status, msg_data = mail.fetch(num, "(RFC822)")
                msg = message_from_bytes(msg_data[0][1])
                emails.append({
                    "from": self._decode_header(msg.get("From")),
                    "subject": self._decode_header(msg.get("Subject")) or "(no subject)",
                    "date": msg.get("Date", ""),
                    "body": self._get_body(msg),
                })
            return emails
        finally:
            try:
                mail.logout()
            except Exception:
                pass

    def _decode_header(self, value):
        return str(make_header(decode_header(value or "")))

    def _payload_text(self, part):
        payload = part.get_payload(decode=True) or b""
        charset = part.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace").strip()

    def _get_body(self, msg):
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain" and not part.get("Content-Disposition"):
                    return self._payload_text(part)
            return "(no plain-text content)"
        return self._payload_text(msg)

    def sendNotification(self, to_email, action):
        """Notification sa Gmail tuwing mag-login o mag-register."""
        now = datetime.now().strftime("%B %d, %Y %I:%M %p")
        body = (
            "Hello!\n\n"
            "This is a notification from the SIA2 Project system.\n"
            "Activity: " + action + "\n"
            "Time: " + now + "\n\n"
            "If this wasn't you, please ignore or change your password."
        )
        self.sendEmail(to_email, "SIA2 Project - " + action, body)

    # ---------------------------------------------------------------
    # 3B.3 FAKE DATA GENERATION (10 fields, generated data, storage)
    # ---------------------------------------------------------------
    def generateFakeData(self, fields=None, count=1):
        fields = fields or FAKE_FIELDS
        records = []
        for _ in range(count):
            gender = random.choice(["Male", "Female"])
            first = random.choice(MALE_NAMES if gender == "Male" else FEMALE_NAMES)
            last = random.choice(LAST_NAMES)
            birth = date.today() - timedelta(days=random.randint(18 * 365, 55 * 365))

            pool = {
                "Full Name": first + " " + last,
                "Email": first.lower() + "." + last.lower() + str(random.randint(10, 99))
                         + "@" + random.choice(EMAIL_DOMAINS),
                "Phone": "09" + "".join(str(random.randint(0, 9)) for _ in range(9)),
                "Address": str(random.randint(1, 999)) + " " + random.choice(STREETS)
                           + ", " + random.choice(CITIES),
                "Birthdate": birth.isoformat(),
                "Age": str((date.today() - birth).days // 365),
                "Gender": gender,
                "Username": first.lower() + str(random.randint(100, 999)),
                "Company": random.choice(COMPANIES),
                "Job Title": random.choice(JOBS),
            }
            records.append({field: pool[field] for field in fields})
        return records

    def saveFakeData(self, records):
        """I-save ang generated records sa database (Storage)."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = self._connect()
        for record in records:
            conn.execute(
                "INSERT INTO fake_data (data, created_at) VALUES (?, ?)",
                (json.dumps(record), now),
            )
        conn.commit()
        conn.close()
        return len(records)

    def getStoredFakeData(self):
        """Ibinabalik ang (id, record_dict, created_at)."""
        conn = self._connect()
        rows = conn.execute("SELECT id, data, created_at FROM fake_data ORDER BY id").fetchall()
        conn.close()
        return [(row[0], json.loads(row[1]), row[2]) for row in rows]

    def exportFakeDataCsv(self, path):
        rows = self.getStoredFakeData()
        if not rows:
            raise ValueError("No stored data yet. Save some data first.")

        columns = [field for field in FAKE_FIELDS if any(field in row[1] for row in rows)]
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["ID", "Saved At"] + columns)
            for row_id, record, saved_at in rows:
                writer.writerow([row_id, saved_at] + [record.get(column, "") for column in columns])
        return len(rows)


# Tatakbo lang ito kapag ang utilities.py mismo ang ni-run
if __name__ == "__main__":
    util = UtilitiesSystem()
    print(util.generateFakeData(["Full Name", "Email", "Age"], 2))