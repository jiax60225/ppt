(() => {
  const IMAGE_EXTS = new Set([".png", ".jpg", ".jpeg", ".gif", ".webp"]);
  const DRAFT_KEY = "ppt.workbench.draft.v1";

  const fileInput = document.getElementById("file-input");
  const dirInput = document.getElementById("dir-input");
  const loadSampleBtn = document.getElementById("load-sample");
  const loadLayoutsBtn = document.getElementById("load-layouts");
  const themeSelect = document.getElementById("theme-select");
  const densitySelect = document.getElementById("density-select");
  const autoSplitBtn = document.getElementById("auto-split-btn");
  const undoSplitBtn = document.getElementById("undo-split-btn");
  const insertBreakBtn = document.getElementById("insert-break-btn");
  const renderBtn = document.getElementById("render-btn");
  const downloadBtn = document.getElementById("download-btn");
  const markdownInput = document.getElementById("markdown-input");
  const sourceName = document.getElementById("source-name");
  const editorStats = document.getElementById("editor-stats");
  const assetStats = document.getElementById("asset-stats");
  const previewStatus = document.getElementById("preview-status");
  const previewMeta = document.getElementById("preview-meta");
  const alertBox = document.getElementById("alert-box");
  const emptyPreview = document.getElementById("empty-preview");
  const previewFrame = document.getElementById("preview-frame");
  const previewMode = document.getElementById("preview-mode");
  const overflowPages = document.getElementById("overflow-pages");
  const draftStatus = document.getElementById("draft-status");
  const downloadSource = document.getElementById("download-source");
  const attachInput = document.getElementById("attach-input");
  const attachLabel = document.getElementById("attach-label");

  const state = {
    title: "未命名",
    sampleMarkdown: "",
    sampleTitle: "markdown-template",
    useSampleAssets: false,
    images: {},
    latestHtml: null,
    hasRendered: false,
    preSplitSnapshot: null,
    revision: 0,
    importId: 0,
    dirty: false,
    draft: null,
    maxBytes: 20 * 1024 * 1024,
    assetPrefix: "",
  };

  function fileExt(name) {
    const idx = name.lastIndexOf(".");
    return idx >= 0 ? name.slice(idx).toLowerCase() : "";
  }

  function fileStem(name) {
    return name.replace(/\.[^.]+$/, "") || "slides";
  }

  function updateEditorStats() {
    const text = markdownInput.value;
    const lines = text ? text.split(/\r\n|\r|\n/).length : 0;
    editorStats.textContent = `${text.length} 字符 / ${lines} 行`;
    downloadSource.disabled = !text.trim();

    const imageKeys = Object.keys(state.images);
    if (state.useSampleAssets && imageKeys.length > 0) {
      assetStats.textContent = `已关联内置示例配图目录，另加载 ${imageKeys.length} 张本地图片`;
    } else if (state.useSampleAssets) {
      assetStats.textContent = "已关联内置示例配图目录";
    } else if (imageKeys.length > 0) {
      assetStats.textContent = `已关联 ${imageKeys.length} 张本地图片`;
    } else {
      assetStats.textContent = "未附加本地图片";
    }
  }

  function showAlert(kind, summary, items = []) {
    alertBox.hidden = false;
    alertBox.className = `alert-box ${kind === "error" ? "is-error" : "is-warning"}`;
    alertBox.textContent = "";

    const header = document.createElement("div");
    header.textContent = summary;
    alertBox.appendChild(header);

    if (items.length > 0) {
      const list = document.createElement("ul");
      for (const item of items) {
        const li = document.createElement("li");
        li.textContent = item;
        list.appendChild(li);
      }
      alertBox.appendChild(list);
    }
  }

  function clearAlert() {
    alertBox.hidden = true;
    alertBox.textContent = "";
  }

  function markPreviewStale() {
    overflowPages.hidden = true;
    overflowPages.replaceChildren();
    state.revision += 1;
    state.latestHtml = null;
    downloadBtn.disabled = true;
    if (state.hasRendered) {
      previewStatus.className = "status-badge status-stale";
      previewStatus.textContent = "预览已过期";
      previewMeta.textContent = "源稿或排版选项已修改，请重新生成预览后再下载";
    } else {
      previewStatus.className = "status-badge status-idle";
      previewStatus.textContent = "待生成";
      previewMeta.textContent = "点击「生成预览」查看分页效果";
    }
  }

  function saveDraft() {
    try {
      if (localStorage.getItem(DRAFT_KEY) !== state.draft) {
        throw new Error("草稿已在其他窗口更改");
      }
      const value = JSON.stringify({
        title: state.title, markdown: markdownInput.value, sample: state.useSampleAssets,
        assetPrefix: state.assetPrefix, hadImages: Object.keys(state.images).length > 0 || !attachLabel.hidden,
      });
      localStorage.setItem(DRAFT_KEY, value);
      state.draft = value;
      draftStatus.className = "";
      draftStatus.textContent = "草稿已存本机（仅文本）";
    } catch {
      draftStatus.className = "is-error";
      draftStatus.textContent = "草稿保存失败，请下载 .md";
    }
  }

  function restoreDraft() {
    try {
      state.draft = localStorage.getItem(DRAFT_KEY);
      if (state.draft === null) return;
      const draft = JSON.parse(state.draft);
      if (typeof draft.markdown !== "string" || typeof draft.title !== "string") throw new Error();
      state.title = draft.title;
      state.useSampleAssets = draft.sample === true;
      state.assetPrefix = draft.assetPrefix || "";
      markdownInput.value = draft.markdown;
      sourceName.textContent = state.title + ".md";
      state.dirty = true;
      attachLabel.hidden = !draft.hadImages;
      draftStatus.textContent = draft.hadImages ? "已恢复草稿，请重新关联原目录" : "已恢复本机草稿";
    } catch {
      draftStatus.className = "is-error";
      draftStatus.textContent = "草稿读取失败，请及时下载 .md";
    }
  }

  function editorChanged() {
    state.importId += 1;
    state.dirty = true;
    clearAlert();
    updateEditorStats();
    markPreviewStale();
    saveDraft();
  }

  function replaceSource(name, text, images, sample = false, prefix = "") {
    if (state.dirty && !window.confirm("替换当前文稿并清除其本机草稿？如需保留，请先取消并下载 .md。")) return false;
    if (state.draft !== null) {
      try {
        if (localStorage.getItem(DRAFT_KEY) === state.draft) localStorage.removeItem(DRAFT_KEY);
        state.draft = null;
      } catch {
        showAlert("error", "无法清除本机草稿，已保留当前文稿。");
        return false;
      }
    }
    state.importId += 1;
    state.dirty = false;
    state.title = fileStem(name);
    state.useSampleAssets = sample;
    state.images = images;
    state.assetPrefix = prefix;
    attachLabel.hidden = true;
    draftStatus.className = "";
    draftStatus.textContent = "编辑后自动保存到本机浏览器";
    sourceName.textContent = name;
    markdownInput.value = text;
    clearSplitUndo();
    clearAlert();
    updateEditorStats();
    markPreviewStale();
    return true;
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(new Error(`读取文件失败：${file.name}`));
      reader.readAsDataURL(file);
    });
  }

  function normalizePath(path) {
    return path.replace(/\\/g, "/").replace(/^\.\//, "");
  }

  async function importFiles(fileList, attachOnly = false) {
    const id = ++state.importId;
    const files = [...fileList];
    const mdFiles = attachOnly ? [] : files.filter((file) => {
      const ext = fileExt(file.name);
      return ext === ".md" || ext === ".markdown";
    });
    const imageFiles = files.filter((file) => IMAGE_EXTS.has(fileExt(file.name)));

    if (mdFiles.length === 0 && imageFiles.length === 0) {
      showAlert("error", attachOnly ? "目录中没有可用的配图。" : "所选文件里没有找到 .md 文稿或支持的图片（PNG/JPEG/GIF/WebP）。");
      return;
    }

    let mdFile = null;
    let basePrefix = attachOnly ? state.assetPrefix : "";
    if (mdFiles.length > 0) {
      mdFiles.sort((a, b) => (a.webkitRelativePath || a.name).length - (b.webkitRelativePath || b.name).length);
      mdFile = mdFiles[0];
      const fullRel = normalizePath(mdFile.webkitRelativePath || mdFile.name);
      const slash = fullRel.lastIndexOf("/");
      basePrefix = slash >= 0 ? fullRel.slice(0, slash + 1) : "";
    }

    const nextImages = mdFile ? {} : { ...state.images };
    for (const img of imageFiles) {
      let rel = normalizePath(img.webkitRelativePath || img.name);
      if (basePrefix && rel.startsWith(basePrefix)) {
        rel = rel.slice(basePrefix.length);
      }
      nextImages[rel] = img;
    }

    let text;
    try {
      if (mdFile) text = await mdFile.text();
    } catch {
      if (id === state.importId) showAlert("error", "读取 Markdown 文件失败，已保留当前文稿。");
      return;
    }
    if (id !== state.importId) return;
    if (mdFile) {
      if (!replaceSource(mdFile.name, text, nextImages, false, basePrefix)) return;
    } else {
      state.images = nextImages;
      clearAlert();
      updateEditorStats();
      markPreviewStale();
      if (state.dirty) saveDraft();
    }

    if (mdFiles.length > 1) {
      showAlert("warning", `目录内共有 ${mdFiles.length} 个 Markdown 文件，已载入：${mdFile.name}`);
    }
  }

  function checkSize(bytes) {
    if (bytes > state.maxBytes) {
      throw new Error(`请求体积超过 ${state.maxBytes / 1024 / 1024} MB 限制，请缩短文稿或压缩引用的图片。`);
    }
  }

  async function renderPayload(revision) {
    const payload = {
      markdown: markdownInput.value,
      theme: themeSelect.value,
      density: densitySelect.value || "standard",
      title: state.title,
      useSampleAssets: state.useSampleAssets,
      images: {},
    };
    const base = JSON.stringify(payload);
    let bytes = new Blob([base]).size;
    checkSize(bytes);
    const files = state.images;
    if (!Object.keys(files).length) return base;

    const response = await fetch("/api/image-paths", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ markdown: payload.markdown }),
    });
    const data = await response.json();
    if (revision !== state.revision) return;
    if (!response.ok) throw new Error(data.error || "解析图片引用失败");
    const paths = data.paths.filter(path => Object.hasOwn(files, path));
    for (const path of paths) bytes += 4 * Math.ceil(files[path].size / 3);
    checkSize(bytes);
    for (const path of paths) {
      if (revision !== state.revision) return;
      const key = path.split("/").map(encodeURIComponent).join("/");
      payload.images[key] = await readFileAsDataUrl(files[path]);
    }
    const body = JSON.stringify(payload);
    checkSize(new Blob([body]).size);
    return body;
  }

  function fitPreview() {
    const shell = previewFrame.parentElement;
    if (!shell.clientWidth || !shell.clientHeight) return;
    const phone = previewMode.value === "phone";
    // 桌面画布 1200 × 675，边距和间隔共 44 px。翻页栏独立保留可点击的高度。
    const width = phone ? 390 : 1232;
    const controlsHeight = 36;
    const slideHeight = 675 + 44;
    const fit = Math.min(shell.clientWidth / width, (shell.clientHeight - controlsHeight) / slideHeight);
    const zoom = phone ? 1 : 1 / Math.max(0.25, Math.min(1, fit));
    const height = phone ? 844 : Math.max(771, Math.ceil(slideHeight + controlsHeight * zoom));
    const scale = Math.min(shell.clientWidth / width, shell.clientHeight / height);
    const doc = previewFrame.contentDocument;
    const controls = doc?.querySelector(".deck-controls");
    if (controls) controls.style.zoom = doc.fullscreenElement ? "1" : String(zoom);
    previewFrame.style.width = width + "px";
    previewFrame.style.height = height + "px";
    previewFrame.style.transform = `scale(${scale}) translate(-50%, -50%)`;
  }

  function inspectOverflow() {
    overflowPages.hidden = true;
    overflowPages.replaceChildren();
    const doc = previewFrame.contentDocument;
    if (!state.latestHtml || !doc || previewMode.value !== "desktop") return;
    const slides = [...doc.querySelectorAll(".slide")];
    const hidden = slides.filter(slide => slide.hidden);
    // 一次布局测完所有页，保留播放器当前页和滚动位置。
    hidden.forEach(slide => { slide.hidden = false; });
    const overflowing = [];
    slides.forEach((slide, index) => {
      const content = slide.querySelector(".slide__content");
      if (content.scrollHeight > content.clientHeight + 1) overflowing.push(index + 1);
    });
    hidden.forEach(slide => { slide.hidden = true; });
    if (!overflowing.length) return;
    overflowPages.append("以下页面需要滚动，点击查看并按需拆页");
    for (const page of overflowing) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "mini-btn";
      button.textContent = `第 ${page} 页`;
      button.addEventListener("click", () => {
        doc.dispatchEvent(new CustomEvent("preview-slide", { detail: page }));
        previewFrame.focus();
      });
      overflowPages.appendChild(button);
    }
    overflowPages.hidden = false;
  }

  async function generatePreview() {
    clearAlert();
    overflowPages.hidden = true;
    if (!markdownInput.value.trim()) {
      previewStatus.className = "status-badge status-error";
      previewStatus.textContent = "内容为空";
      previewMeta.textContent = "请先输入或导入 Markdown 内容";
      downloadBtn.disabled = true;
      showAlert("error", "请先输入或导入 Markdown 内容。");
      return;
    }

    renderBtn.disabled = true;
    downloadBtn.disabled = true;
    const prevLabel = renderBtn.textContent;
    const revision = state.revision;
    renderBtn.textContent = "生成中...";

    try {
      const payloadText = await renderPayload(revision);
      if (revision !== state.revision) return;
      const response = await fetch("/api/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payloadText,
      });
      const data = await response.json();
      if (revision !== state.revision) {
        return;
      }
      if (!response.ok) {
        throw new Error(data.error || "生成失败");
      }

      state.latestHtml = data.html;
      state.hasRendered = true;

      emptyPreview.hidden = true;
      previewFrame.hidden = false;
      fitPreview();
      previewFrame.srcdoc = data.html;

      downloadBtn.disabled = false;
      const themeLabel = themeSelect.options[themeSelect.selectedIndex]?.textContent || data.theme;
      const densityLabel = densitySelect.options[densitySelect.selectedIndex]?.textContent || "标准";
      previewStatus.className = "status-badge status-ready";
      previewStatus.textContent = `已生成 ${data.pageCount} 页`;
      previewMeta.textContent = `当前主题：${themeLabel}｜密度：${densityLabel}，可下载离线 HTML`;

      if (data.warnings?.length) {
        showAlert("warning", "预览生成成功，以下页面建议关注：", data.warnings);
      }
    } catch (error) {
      if (revision !== state.revision) {
        return;
      }
      state.latestHtml = null;
      downloadBtn.disabled = true;
      previewStatus.className = "status-badge status-error";
      previewStatus.textContent = "生成失败";
      previewMeta.textContent = "生成失败，请修正源稿或排版选项后重试";
      showAlert("error", error.message || "生成失败，请检查输入内容。");
    } finally {
      renderBtn.disabled = false;
      renderBtn.textContent = prevLabel;
    }
  }

  async function autoSplitMarkdown() {
    clearAlert();
    if (!markdownInput.value.trim()) {
      showAlert("error", "请先输入或导入 Markdown 内容。");
      return;
    }

    autoSplitBtn.disabled = true;
    const revision = state.revision;
    try {
      const response = await fetch("/api/split", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          markdown: markdownInput.value,
          density: densitySelect.value || "standard",
          splitH3: true,
        }),
      });
      const data = await response.json();
      if (revision !== state.revision) {
        return;
      }
      if (!response.ok) {
        throw new Error(data.error || "自动拆页失败");
      }
      if (!data.insertedBreaks) {
        showAlert("warning", "未找到可自动拆分的位置。指定版式的页面会保持完整，长段落、表格或代码块可手动分段。");
        return;
      }

      state.preSplitSnapshot = markdownInput.value;
      undoSplitBtn.hidden = false;
      markdownInput.value = data.markdown;
      editorChanged();
      showAlert(
        "warning",
        `已自动插入 ${data.insertedBreaks} 处分页符（可点击「撤销拆页」还原），请重新点击「生成预览」查看效果。`
      );
    } catch (error) {
      if (revision === state.revision) {
        showAlert("error", error.message || "自动拆页失败。");
      }
    } finally {
      autoSplitBtn.disabled = false;
    }
  }

  function undoAutoSplit() {
    if (state.preSplitSnapshot === null) {
      return;
    }
    markdownInput.value = state.preSplitSnapshot;
    clearSplitUndo();
    editorChanged();
  }

  function clearSplitUndo() {
    state.preSplitSnapshot = null;
    undoSplitBtn.hidden = true;
  }

  function insertPageBreakAtCursor() {
    const start = markdownInput.selectionStart ?? markdownInput.value.length;
    const end = markdownInput.selectionEnd ?? start;
    const before = markdownInput.value.slice(0, start);
    const after = markdownInput.value.slice(end);
    const prefix = before && !before.endsWith("\n\n") ? (before.endsWith("\n") ? "\n" : "\n\n") : "";
    const suffix = after && !after.startsWith("\n\n") ? (after.startsWith("\n") ? "\n" : "\n\n") : "";
    const snippet = `${prefix}---${suffix || "\n\n"}`;
    markdownInput.value = before + snippet + after;
    clearSplitUndo();
    const cursor = before.length + snippet.length;
    markdownInput.focus();
    markdownInput.setSelectionRange(cursor, cursor);
    editorChanged();
  }

  function downloadFile(text, extension, type) {
    if (!text) return;
    const blob = new Blob([text], { type: type + ";charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${state.title || "slides"}.${extension}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function bootstrap() {
    try {
      const response = await fetch("/api/bootstrap");
      const data = await response.json();
      for (const theme of data.themes || []) {
        const option = document.createElement("option");
        option.value = theme.id;
        option.textContent = `${theme.label}（${theme.id}）`;
        themeSelect.appendChild(option);
      }
      themeSelect.value = data.defaultTheme || "report-light";

      for (const density of data.densities || []) {
        const option = document.createElement("option");
        option.value = density.id;
        option.textContent = density.label;
        densitySelect.appendChild(option);
      }
      densitySelect.value = data.defaultDensity || "standard";

      state.sampleMarkdown = data.sampleMarkdown || "";
      state.sampleTitle = data.sampleTitle || "markdown-template";
      loadLayoutsBtn.disabled = !data.layoutMarkdown;
      loadLayoutsBtn.addEventListener("click", () => {
        if (replaceSource(data.layoutTitle + ".md", data.layoutMarkdown, {})) generatePreview();
      });
      state.maxBytes = data.maxRequestBytes || state.maxBytes;
      if (!state.revision && !state.dirty) {
        const demo = new URLSearchParams(location.search).get("demo");
        if (demo === "layouts") {
          loadLayoutsBtn.click();
        } else if (demo === "1" && state.sampleMarkdown) {
          loadSampleBtn.click();
          await generatePreview();
        }
      }
    } catch {
      showAlert("error", "无法连接本地转换服务，请确认服务已启动。");
    }
    updateEditorStats();
  }

  for (const input of [fileInput, dirInput, attachInput]) {
    input.addEventListener("change", () => {
      if (input.files.length) importFiles(input.files, input === attachInput);
      input.value = "";
    });
  }

  loadSampleBtn.addEventListener("click", () => {
    if (!state.sampleMarkdown) {
      showAlert("error", "未找到内置语法模板。");
      return;
    }
    replaceSource(state.sampleTitle + ".md", state.sampleMarkdown, {}, true);
  });

  markdownInput.addEventListener("input", () => {
    clearSplitUndo();
    editorChanged();
  });

  markdownInput.addEventListener("dragover", (event) => {
    event.preventDefault();
    markdownInput.classList.add("drag-over");
  });

  markdownInput.addEventListener("dragleave", () => {
    markdownInput.classList.remove("drag-over");
  });

  markdownInput.addEventListener("drop", (event) => {
    event.preventDefault();
    markdownInput.classList.remove("drag-over");
    const files = [...(event.dataTransfer?.files || [])];
    if (files.length === 0) {
      return;
    }
    importFiles(files);
  });

  themeSelect.addEventListener("change", markPreviewStale);
  densitySelect.addEventListener("change", markPreviewStale);
  autoSplitBtn.addEventListener("click", autoSplitMarkdown);
  undoSplitBtn.addEventListener("click", undoAutoSplit);
  insertBreakBtn.addEventListener("click", insertPageBreakAtCursor);
  renderBtn.addEventListener("click", generatePreview);
  downloadBtn.addEventListener("click", () => downloadFile(state.latestHtml, "html", "text/html"));
  downloadSource.addEventListener("click", () => downloadFile(markdownInput.value, "md", "text/markdown"));
  previewFrame.addEventListener("load", () => {
    previewFrame.contentDocument?.addEventListener("fullscreenchange", fitPreview);
    fitPreview();
    inspectOverflow();
  });
  previewMode.addEventListener("change", () => {
    fitPreview();
    inspectOverflow();
  });
  new ResizeObserver(fitPreview).observe(previewFrame.parentElement);
  window.addEventListener("beforeunload", event => {
    if (state.dirty && draftStatus.classList.contains("is-error")) {
      event.preventDefault();
      event.returnValue = true;
    }
  });

  restoreDraft();
  bootstrap();
})();
