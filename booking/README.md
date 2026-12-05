Thesis support booking site with referrals (stage one)

A small website where students book and pay for thesis support, and where people who share a referral link earn a commission on the payments it brings in. It is separate from LitAssist and lives in this folder only.

What students see

A home page listing your services and prices, a booking form (service, contact details, research topic, preferred date and time, online or in person) and a Paystack checkout that takes MTN MoMo, Telecel Cash, AirtelTigo Money and cards. After paying they see a confirmation page and Paystack emails a receipt. The terms page makes clear the service is coaching and feedback, and students must tick that they understand this before paying.

How referrals work

You add an affiliate in the admin pages and the site gives them a link such as yoursite/r/KOFI23. When a student opens it, the code is remembered on their phone or computer for 60 days. A student belongs to the first link they used, provided they had not already paid you before. Nobody earns on their own bookings (matched by email and phone number). Every payment on the student's first booking earns 10%, including later part payments on that booking. Payments on later bookings earn 5% for 12 months after the first payment. Commission is worked out on what you actually receive after the Paystack fee. Each commission waits 14 days before it becomes payable, and is cancelled if you mark the payment as refunded in that time. All of these numbers can be changed in Admin, Settings, and the public affiliate terms page updates itself to match.

What you do in the admin pages (yoursite/admin)

Dashboard: money received, open bookings, and who is owed commission. Pay an affiliate by MoMo, then type the MoMo transaction ID and click Paid to record it.
Bookings: every paid booking, with the student's details and a WhatsApp button. Change the status as the work progresses. To take a part payment, enter an amount under Request another payment and send the student the link it creates.
Affiliates: add people, copy their links, see clicks, referred students and what each has earned and been paid.
Services: the starting services and prices are placeholders. Replace them with your own before sharing any links.
Settings: commission rates, hold period, minimum payout, payout day and an optional discount for referred students.
Payments and commissions can be downloaded as CSV files for your records.

Before going live

Step 1. Create a Paystack account at paystack.com and complete business verification. Until verified, use the test secret key (starts with sk_test_) to try the whole flow with Paystack's test payments.
Step 2. Host the site. The simplest option is PythonAnywhere. A paid Hacker account (about 5 US dollars a month) is recommended, because free accounts can only contact an approved list of websites and cannot use your own domain name. Upload this booking folder, create a Flask web app pointing at wsgi.py, and run pip install -r requirements.txt in a Bash console.
Step 3. Set the environment variables listed in .env.example in your host's settings: SECRET_KEY (a long random string), ADMIN_PASSWORD, PAYSTACK_SECRET_KEY, BASE_URL (your site address beginning with https), BUSINESS_NAME, CONTACT_PHONE and CONTACT_EMAIL. Never put these values in a file you upload to GitHub.
Step 4. In the Paystack dashboard, under Settings, API Keys and Webhooks, set the webhook URL to your BASE_URL followed by /webhooks/paystack. This confirms payments even if a student closes the page before returning to your site.
Step 5. Make a test booking with the test key, check it appears in Admin, then switch to the live key (sk_live_).
Step 6. Back up the database file (instance/booking.db) regularly, for example by downloading it once a week.

Running it on your own computer

Install Python 3.11 or newer, then in this folder run pip install -r requirements.txt, set ADMIN_PASSWORD (and PAYSTACK_SECRET_KEY to test payments), and run python wsgi.py. Open http://127.0.0.1:5000 and http://127.0.0.1:5000/admin.

For developers

Flask with SQLite. booking_app/logic.py holds the referral and commission rules, booking_app/paystack.py the Paystack calls, booking_app/public.py and booking_app/admin.py the pages. Money is stored in pesewas. Run the tests with python -m pytest from this folder.

Left for stage two

Affiliates signing themselves up, a login for affiliates to see their own earnings, and automatic payouts through Paystack transfers.
