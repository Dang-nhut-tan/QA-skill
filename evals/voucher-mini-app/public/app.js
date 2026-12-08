let currentRole = "student";
let currentUserId = "stu-01";

function showBanner(type, message) {
  const banner = document.getElementById("status-banner");
  banner.className = `banner ${type}`;
  banner.textContent = message;
}

function canRedeemInUi(voucher, user) {
  if (!user || user.role !== "student") return { allowed: false, label: "Chỉ dành cho Học sinh" };
  if (voucher.owned) return { allowed: false, label: "Đã sở hữu" };
  if (voucher.expired) return { allowed: false, label: "Đã hết hạn" };
  if (voucher.stock <= 0) return { allowed: false, label: "Hết hàng" };
  if (user.points < voucher.cost) return { allowed: false, label: "Không đủ điểm" };
  return { allowed: true, label: "Đổi ngay" };
}

async function loadStoreData() {
  const res = await fetch("/api/store", {
    headers: { "X-User-Id": currentUserId, "X-Role": currentRole },
  });
  const data = await res.json();
  const summaryEl = document.getElementById("user-summary");
  summaryEl.textContent = `${data.user.name} (${data.user.role}) — Điểm hiện có: ${data.user.points}`;

  const listEl = document.getElementById("voucher-list");
  listEl.innerHTML = "";
  for (const voucher of data.vouchers) {
    const uiCheck = canRedeemInUi(voucher, data.user);
    const card = document.createElement("div");
    card.className = "card";
    card.dataset.testid = `voucher-card-${voucher.code}`;

    const info = document.createElement("div");
    info.innerHTML = `<strong>${voucher.title}</strong> (${voucher.code})<br/>Giá: ${voucher.cost} điểm · Còn lại: ${voucher.stock}`;

    const controls = document.createElement("div");
    controls.className = "controls";

    const qtyInput = document.createElement("input");
    qtyInput.type = "number";
    qtyInput.value = "1";
    qtyInput.dataset.testid = `qty-${voucher.code}`;

    const btn = document.createElement("button");
    btn.textContent = uiCheck.label;
    btn.disabled = !uiCheck.allowed;
    btn.dataset.testid = `redeem-btn-${voucher.code}`;
    btn.addEventListener("click", () => handleRedeem(voucher.code, Number(qtyInput.value || 1)));

    controls.appendChild(qtyInput);
    controls.appendChild(btn);
    card.appendChild(info);
    card.appendChild(controls);
    listEl.appendChild(card);
  }
}

async function handleRedeem(voucherCode, quantity) {
  const res = await fetch("/api/redeem", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": currentUserId,
      "X-Role": currentRole,
    },
    body: JSON.stringify({ voucherCode, quantity }),
  });

  if (res.status >= 400 && res.status < 500) {
    const errPayload = await res.json();
    showBanner("error", errPayload.error || "Yêu cầu không hợp lệ.");
    return;
  }

  // BUG-003 (INTENTIONAL EVAL SEED): 5xx errors are swallowed without checking `res.ok`,
  // causing the UI to display a false success message when the backend fails with 500.
  const payload = await res.json().catch(() => ({}));
  showBanner("success", payload.message || "Đổi quà thành công! Vui lòng kiểm tra ví quà.");
  await loadStoreData();
}

document.getElementById("role-select").addEventListener("change", async (event) => {
  currentRole = event.target.value;
  currentUserId = currentRole === "parent" ? "par-01" : "stu-01";
  await loadStoreData();
});

loadStoreData();
