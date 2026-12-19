const menuButton = document.querySelector(".menu-toggle");
const navLinks = document.querySelector(".nav-links");

if (menuButton && navLinks) {
  menuButton.addEventListener("click", () => {
    const isExpanded = menuButton.getAttribute("aria-expanded") === "true";
    menuButton.setAttribute("aria-expanded", String(!isExpanded));
    navLinks.classList.toggle("is-open", !isExpanded);
  });

  navLinks.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      menuButton.setAttribute("aria-expanded", "false");
      navLinks.classList.remove("is-open");
    }
  });
}

const authForm = document.querySelector("[data-auth-form]");

if (authForm) {
  const formStatus = authForm.querySelector("[data-form-status]");
  const submitButton = authForm.querySelector('button[type="submit"]');
  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    formStatus.textContent = "";
    delete formStatus.dataset.state;

    if (authForm.dataset.authForm === "register") {
      const password = authForm.elements.namedItem("password").value;
      const confirmation = authForm.elements.namedItem("confirm_password").value;

      if (password !== confirmation) {
        formStatus.textContent = "The passwords do not match.";
        formStatus.dataset.state = "error";
        authForm.elements.namedItem("confirm_password").focus();
        return;
      }
    }

    const payload = Object.fromEntries(new FormData(authForm).entries());
    submitButton.disabled = true;

    try {
      const response = await fetch(authForm.action, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const result = await response.json();

      if (!response.ok) {
        const detail = Array.isArray(result.detail)
          ? result.detail.map((issue) => issue.msg).join(" ")
          : result.detail;
        formStatus.textContent = detail || "The request could not be completed.";
        formStatus.dataset.state = "error";
        return;
      }

      if (authForm.dataset.authForm === "login") {
        window.location.assign(authForm.dataset.successUrl);
        return;
      }

      formStatus.textContent =
        "Your account is ready. You can now log in.";
      formStatus.dataset.state = "success";
    } catch (error) {
      console.error("Authentication request failed.", error);
      formStatus.textContent =
        "Could not reach the backend. Check that it is running and try again.";
      formStatus.dataset.state = "error";
    } finally {
      submitButton.disabled = false;
    }
  });
}

const repoChat = document.querySelector("[data-repo-chat]");

if (repoChat) {
  const ingestForm = repoChat.querySelector("[data-ingest-form]");
  const ingestStatus = repoChat.querySelector("[data-ingest-status]");
  const ingestButton = repoChat.querySelector("[data-ingest-submit]");
  const repositoryList = repoChat.querySelector("[data-repository-list]");
  const repositoryStatus = repoChat.querySelector("[data-repository-status]");
  const chatTitle = repoChat.querySelector("[data-chat-title]");
  const readyLabel = repoChat.querySelector("[data-ready-label]");
  const messages = repoChat.querySelector("[data-messages]");
  const questionForm = repoChat.querySelector("[data-question-form]");
  const questionInput = questionForm.elements.namedItem("question");
  const questionButton = repoChat.querySelector("[data-question-submit]");
  const emptyState = repoChat.querySelector("[data-empty-state]");
  const repositoriesById = new Map();
  let selectedRepositoryId = null;

  function setStatus(element, message, state) {
    element.textContent = message;
    if (state) {
      element.dataset.state = state;
    } else {
      delete element.dataset.state;
    }
  }

  function addMessage(message) {
    const bubble = document.createElement("article");
    bubble.className = `conversation-message conversation-${message.role}`;

    const label = document.createElement("span");
    label.className = "conversation-role";
    label.textContent = message.role === "assistant" ? "RepoTalk" : "You";
    bubble.append(label);

    const content = document.createElement("p");
    content.textContent = message.content;
    bubble.append(content);

    if (message.role === "assistant" && message.sources?.length) {
      const sourceList = document.createElement("div");
      sourceList.className = "conversation-sources";
      message.sources.forEach((source) => {
        const sourceLink = document.createElement("a");
        sourceLink.textContent = source.file_path || "View source";
        try {
          const url = new URL(source.github_url);
          if (url.protocol === "https:" && url.hostname === "github.com") {
            sourceLink.href = url.href;
            sourceLink.target = "_blank";
            sourceLink.rel = "noopener noreferrer";
          }
        } catch (error) {
          console.warn("Skipping an invalid source URL.", error);
        }
        sourceList.append(sourceLink);
      });
      bubble.append(sourceList);
    }

    messages.append(bubble);
    emptyState.hidden = true;
    messages.scrollTop = messages.scrollHeight;
  }

  async function loadMessages(repositoryId) {
    selectedRepositoryId = repositoryId;
    const repository = repositoriesById.get(repositoryId);
    const ready = repository?.status === "ready";
    chatTitle.textContent = repository
      ? `${repository.owner}/${repository.name}`
      : "Select a ready repository";
    readyLabel.textContent = ready ? "Repository ready" : "Not ready";
    readyLabel.dataset.state = ready ? "ready" : "pending";
    questionInput.disabled = !ready;
    questionButton.disabled = !ready;
    repositoryList.querySelectorAll("[data-repository-id]").forEach((button) => {
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.repositoryId === repositoryId),
      );
    });
    messages.replaceChildren();
    if (!ready) {
      emptyState.hidden = false;
      messages.append(emptyState);
      setStatus(
        repositoryStatus,
        repository ? "Ingestion must complete before you can chat." : "",
        repository ? "error" : "",
      );
      return;
    }

    setStatus(repositoryStatus, "", "");
    try {
      const response = await fetch(
        `/repositories/${encodeURIComponent(repositoryId)}/messages`,
        { credentials: "include" },
      );
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || "Could not load this conversation.");
      }
      if (result.messages.length === 0) {
        emptyState.hidden = false;
        messages.append(emptyState);
      } else {
        result.messages.forEach(addMessage);
      }
    } catch (error) {
      setStatus(repositoryStatus, error.message, "error");
      emptyState.hidden = false;
      messages.append(emptyState);
    }
  }

  async function loadRepositories(preferredRepositoryId) {
    const response = await fetch("/repositories", { credentials: "include" });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.detail || "Could not load your repositories.");
    }

    repositoriesById.clear();
    repositoryList.replaceChildren();

    const sortedRepositories = result.slice().sort(
      (first, second) =>
        Date.parse(second.created_at) - Date.parse(first.created_at),
    );

    if (sortedRepositories.length === 0) {
      const emptyItem = document.createElement("li");
      emptyItem.className = "repository-list-empty";
      emptyItem.textContent = "No repositories yet";
      repositoryList.append(emptyItem);
      await loadMessages("");
      return;
    }

    sortedRepositories.forEach((repository) => {
      repositoriesById.set(repository.id, repository);

      const item = document.createElement("li");
      item.className = "repository-list-item";

      const button = document.createElement("button");
      button.className = "repository-list-button";
      button.type = "button";
      button.dataset.repositoryId = repository.id;
      button.setAttribute("aria-pressed", "false");

      const name = document.createElement("span");
      name.className = "repository-list-name";
      name.textContent = `${repository.owner}/${repository.name}`;

      const status = document.createElement("span");
      status.className = "repository-list-status";
      status.textContent = {
        ready: "Ready",
        processing: "Ingesting",
        failed: "Failed",
      }[repository.status] || "Not ready";
      status.dataset.state = repository.status;

      button.append(name, status);
      button.addEventListener("click", () => {
        loadMessages(repository.id);
        window.history.replaceState(
          null,
          "",
          `/chat?repository_id=${encodeURIComponent(repository.id)}`,
        );
      });

      const deleteButton = document.createElement("button");
      deleteButton.className = "repository-delete-button";
      deleteButton.type = "button";
      deleteButton.textContent = "Delete";
      deleteButton.setAttribute(
        "aria-label",
        `Delete ${repository.owner}/${repository.name}`,
      );
      deleteButton.addEventListener("click", async () => {
        if (!window.confirm(
          `Delete ${repository.owner}/${repository.name} and all its indexed data and conversation?`,
        )) {
          return;
        }

        deleteButton.disabled = true;
        setStatus(repositoryStatus, "", "");
        try {
          const response = await fetch(
            `/repositories/${encodeURIComponent(repository.id)}`,
            { method: "DELETE", credentials: "include" },
          );
          if (!response.ok) {
            const result = await response.json();
            throw new Error(result.detail || "Could not delete this repository.");
          }

          repositoriesById.delete(repository.id);
          await loadRepositories(
            selectedRepositoryId === repository.id
              ? null
              : selectedRepositoryId,
          );
          const nextUrl = selectedRepositoryId
            ? `/chat?repository_id=${encodeURIComponent(selectedRepositoryId)}`
            : "/chat";
          window.history.replaceState(null, "", nextUrl);
          setStatus(repositoryStatus, "Repository and its data deleted.", "success");
        } catch (error) {
          setStatus(repositoryStatus, error.message, "error");
          deleteButton.disabled = false;
        }
      });

      item.append(button, deleteButton);
      repositoryList.append(item);
    });

    const initialRepositoryId = sortedRepositories.some(
      (repository) => repository.id === preferredRepositoryId,
    )
      ? preferredRepositoryId
      : sortedRepositories[0].id;
    await loadMessages(initialRepositoryId);
  }

  ingestForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setStatus(ingestStatus, "Ingesting repository. This may take a little while…", "");
    ingestButton.disabled = true;
    try {
      const response = await fetch("/repo_ingest", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo_url: ingestForm.elements.namedItem("repo_url").value.trim(),
        }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || "Repository ingestion failed.");
      }
      setStatus(ingestStatus, result.message, "success");
      await loadRepositories(result.repository.id);
      window.history.replaceState(
        null,
        "",
        `/chat?repository_id=${encodeURIComponent(result.repository.id)}`,
      );
    } catch (error) {
      setStatus(ingestStatus, error.message, "error");
    } finally {
      ingestButton.disabled = false;
    }
  });

  questionForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = questionInput.value.trim();
    if (!selectedRepositoryId || !question) {
      return;
    }

    questionButton.disabled = true;
    questionInput.disabled = true;
    setStatus(repositoryStatus, "Searching the repository…", "");
    try {
      const response = await fetch(
        `/repositories/${encodeURIComponent(selectedRepositoryId)}/questions`,
        {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question }),
        },
      );
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || "Could not answer this question.");
      }
      addMessage(result.user_message);
      addMessage(result.assistant_message);
      questionInput.value = "";
      setStatus(repositoryStatus, "", "");
    } catch (error) {
      setStatus(repositoryStatus, error.message, "error");
    } finally {
      questionButton.disabled = false;
      questionInput.disabled = false;
      questionInput.focus();
    }
  });

  const requestedRepositoryId = new URLSearchParams(window.location.search)
    .get("repository_id");
  loadRepositories(requestedRepositoryId).catch((error) => {
    setStatus(repositoryStatus, error.message, "error");
  });
}
