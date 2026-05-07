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
 * Show a notification toast.
 */
function showToast(message, type) {
  const toast = document.createElement('div');
  toast.className = `toast toast-${type || 'info'}`;
  toast.textContent = message;
  toast.style.cssText = `
    position: fixed; bottom: 20px; right: 20px; padding: 12px 24px;
    border-radius: 8px; color: #fff; font-size: 0.9rem; z-index: 1000;
    background: ${type === 'error' ? '#ef4444' : type === 'success' ? '#22c55e' : '#6366f1'};
    animation: fadeIn 0.3s ease;
  `;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 3000);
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
