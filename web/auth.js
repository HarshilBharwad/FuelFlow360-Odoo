const tokenKey = "fuelflow_token";
const userKey = "fuelflow_user";
const pendingEmailKey = "fuelflow_pending_email";

const els = {
  message: document.querySelector("#auth-message"),
  loginForm: document.querySelector("#login-form"),
  signupForm: document.querySelector("#signup-form"),
  otpForm: document.querySelector("#otp-form"),
};

function setMessage(text) {
  els.message.textContent = text;
}

function setTab(tab) {
  document.querySelectorAll(".auth-tab").forEach((btn) => btn.classList.toggle("active", btn.dataset.authTab === tab));
  document.querySelectorAll(".auth-form").forEach((form) => form.classList.remove("active"));
  document.querySelector(`#${tab}-form`).classList.add("active");
}

async function request(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Request failed");
  return payload;
}

document.querySelectorAll(".auth-tab").forEach((btn) => btn.addEventListener("click", () => setTab(btn.dataset.authTab)));

els.loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(els.loginForm).entries());
  try {
    const result = await request("/api/auth/login", data);
    localStorage.setItem(tokenKey, result.token);
    localStorage.setItem(userKey, JSON.stringify(result.user));
    location.href = "/";
  } catch (error) {
    setMessage(error.message);
  }
});

els.signupForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(els.signupForm).entries());
  try {
    const result = await request("/api/auth/signup-request", data);
    localStorage.setItem(pendingEmailKey, data.email);
    setTab("otp");
    setMessage(result.sent ? "OTP sent. Check your email." : `OTP could not be emailed, use this code: ${result.otp}`);
    els.otpForm.email.value = data.email;
  } catch (error) {
    setMessage(error.message);
  }
});

els.otpForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(els.otpForm).entries());
  try {
    const result = await request("/api/auth/signup-verify", data);
    localStorage.setItem(tokenKey, result.token);
    localStorage.setItem(userKey, JSON.stringify(result.user));
    location.href = "/";
  } catch (error) {
    setMessage(error.message);
  }
});

const pending = localStorage.getItem(pendingEmailKey);
if (pending) els.otpForm.email.value = pending;
