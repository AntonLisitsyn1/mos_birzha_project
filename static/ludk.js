// Предварительная сумма. Сервер повторяет расчёт по котировке из базы.
const rubles = new Intl.NumberFormat("ru-RU", {style: "currency", currency: "RUB"});

function preview() {
    const form = document.getElementById("ludk");
    const estimate = document.getElementById("estimate");
    const n = Number(form.elements.lots.value);
    const price = Number(form.elements.price.value);
    const change = n * Number(form.dataset.step);
    if (!form.checkValidity()) {
        estimate.textContent = "";
        return;
    }
    const buy = rubles.format(n * (price + change / 2) / 100);
    const sell = rubles.format(n * (price - change / 2) / 100);
    estimate.textContent = "Покупка " + buy;
    if (n <= Number(form.dataset.held)) {
        estimate.textContent += " · Продажа " + sell;
    }
}
document.addEventListener("input", event => {
    if (event.target.closest("#ludk")) preview();
});
preview();

const meme = document.getElementById("ludk-meme");
if (meme) {
    meme.decode().then(() => {
        meme.hidden = false;
        setTimeout(() => meme.remove(), 1000);
    }).catch(() => meme.remove());
}

// Не подменяем цену или количество в заявке, которую сейчас заполняют.
function editingOrder() {
    return document.querySelector("form:focus-within") ||
        [...document.querySelectorAll('input[name="lots"]')].some(input => input.value !== "1");
}

async function refreshMarket() {
    if (document.hidden || editingOrder()) return;
    try {
        const response = await fetch("/", {cache: "no-store"});
        if (!response.ok) return;
        const page = new DOMParser().parseFromString(await response.text(), "text/html");
        const market = page.getElementById("moex");
        if (!market || editingOrder()) return;
        document.getElementById("moex").replaceWith(market);
        for (const selector of [".summary", ".ludk"]) {
            document.querySelector(selector).replaceWith(page.querySelector(selector));
        }
        preview();
    } catch (error) {
        console.warn("Не удалось обновить рынок", error);
    }
}
setInterval(refreshMarket, 30000);
