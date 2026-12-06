# Offline model for tests, CI and demo (no LM Studio needed).
# In the real app chat.py / web_app.py pass their own function
# that calls LM Studio (see ask_lm_studio in web_app.py).

FAQ = [
    (("hours", "open", "часы", "работаете"), "Remote support works 24/7. On-site support is Monday-Friday, 8 AM - 6 PM."),
    (("price", "cost", "how much", "цена", "стоит"), "Remote support is $89/hour or $299/month unlimited. On-site support is $150/hour."),
    (("slow", "медленн", "тормоз"), "Try disk cleanup, update drivers and run a malware scan. If it is still slow, we can connect remotely."),
    (("internet", "wifi", "wi-fi", "интернет"), "Restart your modem and router and check the cables. If it does not help, contact your provider."),
    (("printer", "принтер"), "Restart the printer and the computer, update printer drivers and clear the print queue."),
    (("password", "пароль"), "Never send your password in the chat. Use the 'Forgot password' link on the login page."),
]


def offline_model(prompt):
    low = prompt.lower()
    for keys, answer in FAQ:
        for k in keys:
            if k in low:
                return answer
    return "Thank you for your message. Can you describe the problem in more detail?"


def default_model():
    return offline_model
