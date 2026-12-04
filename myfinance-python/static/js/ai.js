const chatForm = document.getElementById("aiChatForm");
const chatBox = document.getElementById("aiChatBox");
const chatInput = document.getElementById("aiInput");
const submitButton = document.getElementById("aiSubmitButton");

function appendMessage(content, className, isHtml = false) {
  const message = document.createElement("div");
  message.className = className;
  if (isHtml) message.innerHTML = content;
  else message.textContent = content;
  chatBox.appendChild(message);
  chatBox.scrollTop = chatBox.scrollHeight;
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = chatInput.value.trim();
  if (!question) return;

  appendMessage(question, "max-w-2xl ml-auto bg-blue-600 text-white p-3.5 rounded-2xl rounded-tr-sm");
  chatInput.value = "";
  submitButton.disabled = true;
  submitButton.classList.add("opacity-60");

  try {
    const response = await fetch("/api/ai-chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": document.querySelector('meta[name="csrf-token"]').content
      },
      body: JSON.stringify({ question })
    });
    const data = await response.json();
    if (response.status === 401) {
      window.location.assign("/login");
      return;
    }
    if (!response.ok) throw new Error(data.error || "Pertanyaan belum bisa diproses.");
    appendMessage(data.reply, "max-w-2xl bg-indigo-50 text-slate-700 p-3.5 rounded-2xl rounded-tl-sm", true);
  } catch (error) {
    appendMessage(error.message, "max-w-2xl bg-rose-50 text-rose-700 p-3.5 rounded-2xl rounded-tl-sm");
  } finally {
    submitButton.disabled = false;
    submitButton.classList.remove("opacity-60");
    chatInput.focus();
  }
});
