import sqlite3
import hashlib
import hmac
import os
import re
import webbrowser
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog

from utilities import UtilitiesSystem, FAKE_FIELDS

util = UtilitiesSystem()


# Database Initialization
def init_db():
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT
        )
    """)
    conn.commit()
    conn.close()


# Password Hashing with Salt
def hash_password(password, salt=None):
    if salt is None:
        salt = os.urandom(16).hex()  # random salt bawat user
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 100000).hex()
    return salt + "$" + digest


def verify_password(password, stored):
    try:
        salt = stored.split("$")[0]
        return hmac.compare_digest(hash_password(password, salt), stored)
    except (ValueError, IndexError):
        return False


def is_valid_gmail(email):
    return re.fullmatch(r"[A-Za-z0-9._%+-]+@gmail\.com", email) is not None


def notify(email, action):
    """Magpadala ng notification sa Gmail. Hindi hihinto ang app kapag pumalya."""
    try:
        util.sendNotification(email, action)
        return True
    except Exception as error:
        print("Notification failed:", error)
        return False



# 3B.1 URL SHORTENING
def open_url_dialog(parent):
    win = tk.Toplevel(parent)
    win.title("URL Shortening")
    win.geometry("480x330")

    tk.Label(win, text="URL Shortening", font=("Arial", 13, "bold")).pack(pady=10)

    tk.Label(win, text="Original URL:").pack(anchor="w", padx=15)
    original_entry = tk.Entry(win, width=62)
    original_entry.pack(padx=15, pady=3)

    tk.Label(win, text="Shortened URL:").pack(anchor="w", padx=15, pady=(10, 0))
    short_entry = tk.Entry(win, width=62)
    short_entry.pack(padx=15, pady=3)

    status_label = tk.Label(win, text="", fg="gray")
    status_label.pack(pady=5)

    def shorten():
        status_label.config(text="Shortening...")
        win.update()
        try:
            short = util.urlShortener(original_entry.get())
        except Exception as error:
            status_label.config(text="")
            messagebox.showerror("URL Shortener", str(error), parent=win)
            return
        short_entry.delete(0, tk.END)
        short_entry.insert(0, short)
        status_label.config(text="Done! Click 'Test Link'.")

    def test_link():
        if not short_entry.get():
            messagebox.showwarning("Testing", "Shorten a link first.", parent=win)
            return
        webbrowser.open(short_entry.get())

    def copy_link():
        win.clipboard_clear()
        win.clipboard_append(short_entry.get())
        status_label.config(text="Short link copied!")

    row = tk.Frame(win)
    row.pack(pady=10)
    tk.Button(row, text="Shorten", width=12, command=shorten).pack(side="left", padx=4)
    tk.Button(row, text="Test Link", width=12, command=test_link).pack(side="left", padx=4)
    tk.Button(row, text="Copy", width=12, command=copy_link).pack(side="left", padx=4)


#3B.2 SMS (Send at Reply)
def open_sms_dialog(parent):
    win = tk.Toplevel(parent)
    win.title("SMS")
    win.geometry("520x480")

    tk.Label(win, text="SMS", font=("Arial", 13, "bold")).pack(pady=8)

    send_frame = tk.LabelFrame(win, text="Send SMS", padx=10, pady=8)
    send_frame.pack(fill="x", padx=15, pady=5)

    tk.Label(send_frame, text="Phone number (09XXXXXXXXX):").pack(anchor="w")
    phone_entry = tk.Entry(send_frame, width=55)
    phone_entry.pack(pady=3)

    tk.Label(send_frame, text="Message:").pack(anchor="w")
    message_entry = tk.Entry(send_frame, width=55)
    message_entry.pack(pady=3)

    history_frame = tk.LabelFrame(win, text="Messages (select one to reply)", padx=10, pady=8)
    history_frame.pack(fill="both", expand=True, padx=15, pady=5)

    history_list = tk.Listbox(history_frame, width=70, height=8)
    history_list.pack(fill="both", expand=True)

    rows = []

    def refresh():
        rows[:] = util.getSmsLog()
        history_list.delete(0, tk.END)
        for row in rows:
            history_list.insert(tk.END, "[" + row[4] + "] " + row[1] + " " + row[2] + ": " + row[3])

    def send_sms():
        try:
            util.sendSMS(phone_entry.get(), message_entry.get())
        except Exception as error:
            messagebox.showerror("SMS", "SMS failed: " + str(error), parent=win)
            return
        messagebox.showinfo("SMS", "SMS sent to " + phone_entry.get(), parent=win)
        message_entry.delete(0, tk.END)
        refresh()

    def reply_sms():
        selected = history_list.curselection()
        if not selected:
            messagebox.showwarning("Reply", "Select a message from the list first.", parent=win)
            return
        number = rows[selected[0]][2]
        text = simpledialog.askstring("Reply", "Reply to " + number + ":", parent=win)
        if not text:
            return
        try:
            util.replySMS(number, text)
        except Exception as error:
            messagebox.showerror("Reply", "Reply failed: " + str(error), parent=win)
            return
        messagebox.showinfo("Reply", "Reply sent to " + number, parent=win)
        refresh()

    button_row = tk.Frame(win)
    button_row.pack(pady=8)
    tk.Button(button_row, text="Send", width=12, command=send_sms).pack(side="left", padx=4)
    tk.Button(button_row, text="Reply", width=12, command=reply_sms).pack(side="left", padx=4)

    refresh()


# 3B.2 EMAIL (Send at Receive)
def open_email_dialog(parent, user_email):
    win = tk.Toplevel(parent)
    win.title("Email")
    win.geometry("560x680")

    tk.Label(win, text="Email", font=("Arial", 13, "bold")).pack(pady=8)

    send_frame = tk.LabelFrame(win, text="Send Email", padx=10, pady=8)
    send_frame.pack(fill="x", padx=15, pady=5)

    tk.Label(send_frame, text="To:").pack(anchor="w")
    to_entry = tk.Entry(send_frame, width=65)
    to_entry.insert(0, user_email)
    to_entry.pack(pady=3)

    tk.Label(send_frame, text="Subject:").pack(anchor="w")
    subject_entry = tk.Entry(send_frame, width=65)
    subject_entry.pack(pady=3)

    tk.Label(send_frame, text="Message:").pack(anchor="w")
    body_text = tk.Text(send_frame, width=65, height=5)
    body_text.pack(pady=3)

    def send_email():
        try:
            util.sendEmail(to_entry.get(), subject_entry.get(), body_text.get("1.0", tk.END).strip())
        except Exception as error:
            messagebox.showerror("Email", "Email failed: " + str(error), parent=win)
            return
        messagebox.showinfo("Email", "Email sent to " + to_entry.get(), parent=win)
        subject_entry.delete(0, tk.END)
        body_text.delete("1.0", tk.END)

    tk.Button(send_frame, text="Send", width=12, command=send_email).pack(pady=5)

    receive_frame = tk.LabelFrame(win, text="Receive Email (Inbox)", padx=10, pady=8)
    receive_frame.pack(fill="both", expand=True, padx=15, pady=5)

    inbox_list = tk.Listbox(receive_frame, width=70, height=6)
    inbox_list.pack(fill="x")

    viewer = tk.Text(receive_frame, width=65, height=9, state="disabled", wrap="word")
    viewer.pack(pady=5, fill="both", expand=True)

    emails = []

    def receive_emails():
        win.config(cursor="watch")
        win.update()
        try:
            emails[:] = util.receiveEmails(10)
        except Exception as error:
            messagebox.showerror("Email", "Could not read inbox: " + str(error), parent=win)
            return
        finally:
            win.config(cursor="")

        inbox_list.delete(0, tk.END)
        for mail in emails:
            inbox_list.insert(tk.END, mail["from"] + "  |  " + mail["subject"])
        if not emails:
            messagebox.showinfo("Email", "Inbox is empty.", parent=win)

    def show_email(event):
        selected = inbox_list.curselection()
        if not selected:
            return
        mail = emails[selected[0]]
        viewer.config(state="normal")
        viewer.delete("1.0", tk.END)
        viewer.insert(
            tk.END,
            "From: " + mail["from"] + "\nSubject: " + mail["subject"] + "\nDate: " + mail["date"]
            + "\n\n" + mail["body"][:3000],
        )
        viewer.config(state="disabled")

    inbox_list.bind("<<ListboxSelect>>", show_email)
    tk.Button(receive_frame, text="Receive Emails", width=15, command=receive_emails).pack()


#  3B.3 FAKE DATA GENERATION
def format_records(records):
    lines = []
    for number, record in enumerate(records, start=1):
        lines.append("--- Record " + str(number) + " ---")
        for field, value in record.items():
            lines.append(field + ": " + value)
        lines.append("")
    return "\n".join(lines)


def open_fake_data_dialog(parent):
    win = tk.Toplevel(parent)
    win.title("Fake Data Generation")
    win.geometry("520x690")

    tk.Label(win, text="Fake Data Generation", font=("Arial", 13, "bold")).pack(pady=8)

    fields_frame = tk.LabelFrame(win, text="Choose fields (10 options)", padx=10, pady=8)
    fields_frame.pack(fill="x", padx=15, pady=5)

    field_vars = {}
    for index, field in enumerate(FAKE_FIELDS):
        var = tk.BooleanVar(value=True)
        field_vars[field] = var
        tk.Checkbutton(fields_frame, text=field, variable=var).grid(
            row=index // 2, column=index % 2, sticky="w", padx=20
        )

    count_row = tk.Frame(win)
    count_row.pack(pady=5)
    tk.Label(count_row, text="Number of records:").pack(side="left")
    count_spin = tk.Spinbox(count_row, from_=1, to=10, width=5)
    count_spin.pack(side="left", padx=5)

    result_frame = tk.LabelFrame(win, text="Data Generated", padx=10, pady=8)
    result_frame.pack(fill="both", expand=True, padx=15, pady=5)

    result_text = tk.Text(result_frame, width=55, height=14, state="disabled")
    result_text.pack(fill="both", expand=True)

    current = []

    def show_in(text_widget, content):
        text_widget.config(state="normal")
        text_widget.delete("1.0", tk.END)
        text_widget.insert(tk.END, content)
        text_widget.config(state="disabled")

    def generate():
        chosen = [field for field in FAKE_FIELDS if field_vars[field].get()]
        if not chosen:
            messagebox.showwarning("Fake Data", "Choose at least one field.", parent=win)
            return
        try:
            count = int(count_spin.get())
        except ValueError:
            count = 1
        count = max(1, min(count, 10))
        current[:] = util.generateFakeData(chosen, count)
        show_in(result_text, format_records(current))

    def save_data():
        if not current:
            messagebox.showwarning("Storage", "Generate data first.", parent=win)
            return
        saved = util.saveFakeData(current)
        messagebox.showinfo("Storage", str(saved) + " record(s) saved to the database.", parent=win)

    def view_stored():
        rows = util.getStoredFakeData()
        stored = tk.Toplevel(win)
        stored.title("Stored Fake Data")
        stored.geometry("480x500")
        box = tk.Text(stored, width=60, height=28, wrap="word")
        box.pack(fill="both", expand=True, padx=10, pady=10)
        if not rows:
            box.insert(tk.END, "No stored data yet.")
        for row_id, record, saved_at in rows:
            box.insert(tk.END, "#" + str(row_id) + "  (saved " + saved_at + ")\n")
            for field, value in record.items():
                box.insert(tk.END, "   " + field + ": " + value + "\n")
            box.insert(tk.END, "\n")
        box.config(state="disabled")

    def export_csv():
        path = filedialog.asksaveasfilename(
            parent=win, defaultextension=".csv", filetypes=[("CSV file", "*.csv")], initialfile="fake_data.csv"
        )
        if not path:
            return
        try:
            total = util.exportFakeDataCsv(path)
        except Exception as error:
            messagebox.showerror("Export", str(error), parent=win)
            return
        messagebox.showinfo("Export", str(total) + " record(s) exported to CSV.", parent=win)

    button_row = tk.Frame(win)
    button_row.pack(pady=8)
    tk.Button(button_row, text="Generate", width=12, command=generate).pack(side="left", padx=3)
    tk.Button(button_row, text="Save to Storage", width=14, command=save_data).pack(side="left", padx=3)
    tk.Button(button_row, text="View Stored", width=12, command=view_stored).pack(side="left", padx=3)
    tk.Button(button_row, text="Export CSV", width=12, command=export_csv).pack(side="left", padx=3)


# DASHBOARD
def open_dashboard(user_email):
    dashboard = tk.Tk()
    dashboard.title("SIA2 - Main Dashboard & Utilities")
    dashboard.geometry("400x400")

    tk.Label(dashboard, text="Welcome to the System!", font=("Arial", 14, "bold")).pack(pady=15)
    tk.Label(dashboard, text=user_email).pack()

    tk.Button(dashboard, text="1. URL Shortening", width=25,
              command=lambda: open_url_dialog(dashboard)).pack(pady=8)
    tk.Button(dashboard, text="2a. SMS (Send / Reply)", width=25,
              command=lambda: open_sms_dialog(dashboard)).pack(pady=8)
    tk.Button(dashboard, text="2b. Email (Send / Receive)", width=25,
              command=lambda: open_email_dialog(dashboard, user_email)).pack(pady=8)
    tk.Button(dashboard, text="3. Fake Data Generation", width=25,
              command=lambda: open_fake_data_dialog(dashboard)).pack(pady=8)

    dashboard.mainloop()


class MiniProjectApp:
    def __init__(self, root):
        self.root = root
        self.root.title("SIA2 Project - Login & Register")
        self.root.geometry("350x300")

        init_db()
        self.build_login_screen()

    def clear_window(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def build_login_screen(self):
        self.clear_window()

        tk.Label(self.root, text="System Login", font=("Arial", 14, "bold")).pack(pady=10)

        tk.Label(self.root, text="Gmail:").pack()
        self.user_entry = tk.Entry(self.root, width=25)
        self.user_entry.pack(pady=5)

        tk.Label(self.root, text="Password:").pack()
        self.pass_entry = tk.Entry(self.root, show="*", width=25)
        self.pass_entry.pack(pady=5)

        tk.Button(self.root, text="Login", width=15, command=self.handle_login).pack(pady=5)
        tk.Button(self.root, text="Register New Account", width=18, command=self.build_register_screen).pack(pady=5)

    def build_register_screen(self):
        self.clear_window()

        tk.Label(self.root, text="User Registration", font=("Arial", 14, "bold")).pack(pady=10)

        tk.Label(self.root, text="Gmail Address:").pack()
        self.reg_user_entry = tk.Entry(self.root, width=25)
        self.reg_user_entry.pack(pady=5)

        tk.Label(self.root, text="Choose Password:").pack()
        self.reg_pass_entry = tk.Entry(self.root, show="*", width=25)
        self.reg_pass_entry.pack(pady=5)

        tk.Button(self.root, text="Sign Up", width=15, command=self.save_user).pack(pady=10)
        tk.Button(self.root, text="Back to Login", width=15, command=self.build_login_screen).pack()

    def save_user(self):
        email = self.reg_user_entry.get().strip().lower()
        password = self.reg_pass_entry.get()

        if email == "" or password == "":
            messagebox.showerror("Error", "All fields must be filled out!")
            return

        if not is_valid_gmail(email):
            messagebox.showerror("Error", "Please enter a valid Gmail address (example@gmail.com).")
            return

        secure_password = hash_password(password)

        try:
            conn = sqlite3.connect("database.db")
            cursor = conn.cursor()
            cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", (email, secure_password))
            conn.commit()
            conn.close()
        except sqlite3.IntegrityError:
            messagebox.showerror("Error", "That Gmail is already registered! Please login instead.")
            return

        sent = notify(email, "New account registered")
        if sent:
            messagebox.showinfo("Success", "Account registered! A notification was sent to your Gmail.")
        else:
            messagebox.showwarning("Success", "Account registered, but the Gmail notification could not be sent.")
        self.build_login_screen()

    def handle_login(self):
        email = self.user_entry.get().strip().lower()
        password = self.pass_entry.get()

        if email == "" or password == "":
            messagebox.showerror("Error", "Enter Gmail and password!")
            return

        conn = sqlite3.connect("database.db")
        cursor = conn.cursor()
        cursor.execute("SELECT password FROM users WHERE username = ?", (email,))
        result = cursor.fetchone()
        conn.close()

        if result and verify_password(password, result[0]):
            sent = notify(email, "Login successful")
            note = "A notification was sent to your Gmail." if sent else "(Gmail notification could not be sent.)"
            messagebox.showinfo("Welcome", "Login successful, " + email + "!\n" + note)
            self.root.destroy()
            open_dashboard(email)
        else:
            messagebox.showerror("Failed", "Wrong Gmail or password.")


if __name__ == "__main__":
    root = tk.Tk()
    app = MiniProjectApp(root)
    root.mainloop()

# Name: Ginaline Lopez