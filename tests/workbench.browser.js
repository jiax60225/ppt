(async () => {
  const get = id => document.getElementById(id);
  const editor = get("markdown-input");
  const frame = get("preview-frame");
  function check(ok, message) {
    if (!ok) throw new Error(message);
  }
  function edit(text) {
    editor.value = text;
    editor.dispatchEvent(new Event("input"));
  }
  function importDirectory(markdown) {
    const transfer = new DataTransfer();
    transfer.items.add(new File([markdown], "test.md"));
    transfer.items.add(new File([new Uint8Array(16 * 1024 * 1024)], "unused.png", { type: "image/png" }));
    get("dir-input").files = transfer.files;
    get("dir-input").dispatchEvent(new Event("change"));
  }
  async function waitFor(condition, message) {
    for (let i = 0; i < 100; i++) {
      if (condition()) return;
      await new Promise(resolve => setTimeout(resolve, 25));
    }
    throw new Error(message);
  }

  await waitFor(() => get("theme-select").value, "bootstrap");
  if (location.search === "?restore") {
    check(editor.value === "# New edit", "draft recovery");
    document.title = "PASS";
    return;
  }
  get("load-layouts").click();
  await waitFor(() => frame.contentDocument?.querySelectorAll(".slide[data-layout]").length === 5, "layout demo");
  const demo = frame.contentDocument;
  check(!get("download-btn").disabled && get("overflow-pages").hidden, "layout preview");
  demo.getElementById("next").click();
  const columns = demo.querySelectorAll(".slide:not([hidden]) .layout-item");
  check(columns.length === 2 && columns[0].offsetLeft < columns[1].offsetLeft, "two columns");
  const mode = get("preview-mode");
  mode.value = "phone";
  mode.dispatchEvent(new Event("change"));
  await waitFor(() => columns[1].offsetTop > columns[0].offsetTop, "phone stacking");
  mode.value = "desktop";
  mode.dispatchEvent(new Event("change"));
  let reads = 0;
  const read = FileReader.prototype.readAsDataURL;
  FileReader.prototype.readAsDataURL = function (file) {
    reads++;
    return read.call(this, file);
  };
  const source = "# Cover\n\n---\n\n## Long\n\n" + "a  \n".repeat(16);
  importDirectory(source);
  await waitFor(() => editor.value === source, "import");
  get("render-btn").click();
  await waitFor(() => !get("overflow-pages").hidden, "missing overflow warning");
  check(!reads && !get("download-btn").disabled, "unused image read");
  const doc = frame.contentDocument;
  const slide = doc.querySelector(".slide");
  check(slide.offsetWidth * 9 === slide.offsetHeight * 16, "desktop ratio");
  get("overflow-pages").querySelector("button").click();
  check(doc.getElementById("page-indicator").textContent === "2 / 2", "overflow target");
  edit("![large](unused.png)");
  get("render-btn").click();
  await waitFor(() => !get("render-btn").disabled, "size check");
  check(!reads && get("alert-box").textContent.includes("20 MB"), "image size preflight");
  window.confirm = () => true;
  importDirectory("# Old import");
  edit("# New edit");
  await new Promise(resolve => setTimeout(resolve, 100));
  check(editor.value === "# New edit" && get("download-btn").disabled, "stale import");
  window.confirm = () => false;
  get("load-sample").click();
  check(editor.value === "# New edit", "cancel replacement");
  location.replace("/?restore");
})().catch(error => { document.title = "FAIL " + error.message; });
