/* Odoo Shift - Web interface utilities */

/**
 * Format a date string for display.
 */
function formatDate(dateStr) {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  return d.toLocaleString();
}

/**
 * Show a notification toast with stacking and dismiss.
 * @param {string} message
 * @param {'error'|'success'|'info'} type
 * @param {number} duration - Auto-dismiss in ms (0 = sticky)
 */
function showToast(message, type, duration) {
  if (duration === undefined) duration = 4000;
  const container = document.getElementById('toast-container');
  if (!container) return;

  const toast = document.createElement('div');
  toast.className = `toast toast-${type || 'info'}`;

  const msgSpan = document.createElement('span');
  msgSpan.textContent = message;
  msgSpan.style.flex = '1';
  toast.appendChild(msgSpan);

  const dismiss = document.createElement('button');
  dismiss.className = 'toast-dismiss';
  dismiss.innerHTML = '&times;';
  dismiss.addEventListener('click', () => removeToast(toast));
  toast.appendChild(dismiss);

  container.appendChild(toast);

  if (duration > 0) {
    setTimeout(() => removeToast(toast), duration);
  }
}

function removeToast(toast) {
  toast.style.opacity = '0';
  toast.style.transform = 'translateX(100%)';
  toast.style.transition = 'opacity 0.2s, transform 0.2s';
  setTimeout(() => toast.remove(), 200);
}

/**
 * Populate a <select> element from an API endpoint.
 */
async function populateSelect(url, selectIds, labelFn) {
  try {
    const resp = await fetch(url);
    const data = await resp.json();
    for (const selId of selectIds) {
      const sel = document.getElementById(selId);
      if (!sel) continue;
      const keepFirst = sel.options[0] && sel.options[0].value === '';
      const firstOpt = keepFirst ? sel.options[0].outerHTML : '';
      sel.innerHTML = firstOpt;
      if (data.length === 0) {
        if (sel.options[0]) sel.options[0].textContent = 'No items available';
      } else {
        if (keepFirst && sel.options[0]) sel.options[0].textContent = '-- Select --';
        data.forEach(item => {
          const opt = document.createElement('option');
          opt.value = item.id;
          opt.textContent = labelFn(item);
          sel.appendChild(opt);
        });
      }
    }
  } catch (e) {
    console.error('Failed to populate select:', e);
  }
}

/**
 * Submit a JSON POST operation and redirect to the progress page.
 */
function submitOperation(formId, endpoint) {
  const form = document.getElementById(formId);
  if (!form) return;
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    const body = {};
    for (const [k, v] of fd.entries()) {
      if (v !== '') body[k] = v;
    }
    try {
      const resp = await fetch(endpoint, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body),
      });
      if (resp.ok) {
        const data = await resp.json();
        window.location.href = `/operations/${data.task_id}`;
      } else {
        const err = await resp.json();
        showToast(err.detail || 'Operation failed', 'error');
      }
    } catch (err) {
      showToast('Request failed: ' + err.message, 'error');
    }
  });
}

/**
 * Set a button to loading state with spinner.
 */
function setButtonLoading(btn, loading, originalText) {
  if (loading) {
    btn.disabled = true;
    btn.dataset.originalText = btn.textContent;
    btn.innerHTML = '<span class="btn-spinner"></span> ' + (originalText || 'Processing...');
    btn.classList.add('opacity-75');
  } else {
    btn.disabled = false;
    btn.textContent = btn.dataset.originalText || originalText || 'Submit';
    btn.classList.remove('opacity-75');
  }
}

/**
 * Escape HTML for safe display.
 */
function escapeHtml(str) {
  const d = document.createElement('div');
  d.textContent = str;
  return d.innerHTML;
}
