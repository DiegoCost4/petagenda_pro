document.addEventListener('DOMContentLoaded', () => {
  /* ---------- Decoração natalina (Configurações) ---------- */
  const decorationForm = document.getElementById('christmas-decoration-form');
  if (decorationForm) {
    const toggle = document.getElementById('christmas-decoration-toggle');
    const status = document.getElementById('christmas-decoration-status');
    const saveButton = decorationForm.querySelector('button[type="submit"]');
    toggle.addEventListener('change', () => {
      status.textContent = 'Alteração não salva';
    });
    decorationForm.addEventListener('submit', async event => {
      event.preventDefault();
      saveButton.disabled = true;
      status.textContent = 'Salvando...';
      try {
        const response = await fetch(decorationForm.action, {
          method: 'POST',
          body: new FormData(decorationForm),
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
          credentials: 'same-origin'
        });
        if (!response.ok) throw new Error('Falha ao salvar');
        const data = await response.json();
        document.documentElement.classList.toggle('christmas-enabled', data.christmas_decoration_enabled);
        toggle.checked = data.christmas_decoration_enabled;
        status.textContent = data.christmas_decoration_enabled ? 'Ativada' : 'Desativada';
      } catch (error) {
        status.textContent = 'Não foi possível salvar. Tente novamente.';
      } finally {
        saveButton.disabled = false;
      }
    });
  }

  /* ---------- Ocultar valores ---------- */
  const toggleValues = document.getElementById('toggle-values');
  if (toggleValues) {
    const updateToggle = () => {
      const hidden = document.documentElement.classList.contains('values-hidden');
      document.querySelectorAll('option[data-price-label]').forEach(option => {
        if (!option.dataset.visibleLabel) option.dataset.visibleLabel = option.textContent;
        option.textContent = hidden
          ? option.dataset.visibleLabel.replace(/\s-\sR\$\s[\d.,]+$/, '')
          : option.dataset.visibleLabel;
      });
      const label = hidden ? 'Mostrar valores' : 'Ocultar valores';
      toggleValues.setAttribute('aria-label', label);
      toggleValues.setAttribute('title', label);
      toggleValues.setAttribute('aria-pressed', String(hidden));
      toggleValues.querySelector('span').textContent = label;
      toggleValues.querySelector('i').className = `bi ${hidden ? 'bi-eye' : 'bi-eye-slash'} me-1`;
    };
    updateToggle();
    toggleValues.addEventListener('click', () => {
      document.documentElement.classList.toggle('values-hidden');
      try { localStorage.setItem('petagenda-hide-values', String(document.documentElement.classList.contains('values-hidden'))); } catch (error) {}
      updateToggle();
    });
  }

  if (window.bootstrap) {
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => new bootstrap.Tooltip(el));
  }

  /* ---------- Mensagens: sucesso some sozinho ---------- */
  document.querySelectorAll('.toast-area .alert[data-autohide="true"]').forEach(alert => {
    setTimeout(() => {
      if (window.bootstrap && document.body.contains(alert)) bootstrap.Alert.getOrCreateInstance(alert).close();
    }, 4500);
  });

  /* ---------- Confirmação acessível (substitui confirm()) ---------- */
  const modalEl = document.getElementById('confirmModal');
  const modal = modalEl && window.bootstrap ? new bootstrap.Modal(modalEl) : null;
  let pending = null;
  const isDangerous = (form, submitter) => {
    const btn = submitter || form.querySelector('button');
    return form.dataset.confirmVariant === 'danger' || (btn && /danger/.test(btn.className));
  };
  document.addEventListener('submit', event => {
    const form = event.target;
    if (!form.matches('form[data-confirm]')) return;
    if (form.dataset.confirmed === '1') { delete form.dataset.confirmed; return; }
    event.preventDefault();
    const message = form.getAttribute('data-confirm') || 'Confirma esta ação?';
    const submitter = event.submitter || null;
    if (!modal) {
      if (confirm(message)) { form.dataset.confirmed = '1'; form.requestSubmit(submitter); }
      return;
    }
    pending = { form, submitter };
    const danger = isDangerous(form, submitter);
    const okBtn = document.getElementById('confirmOk');
    document.getElementById('confirmMessage').textContent = message;
    document.getElementById('confirmTitle').textContent = form.dataset.confirmTitle || (submitter && submitter.textContent.trim()) || 'Confirmar ação';
    document.getElementById('confirmIcon').classList.toggle('is-danger', danger);
    okBtn.className = `btn ${danger ? 'btn-danger' : 'btn-primary'}`;
    okBtn.textContent = form.dataset.confirmOk || 'Confirmar';
    modal.show();
  }, true);
  if (modalEl) {
    document.getElementById('confirmOk').addEventListener('click', () => {
      if (!pending) return;
      const { form, submitter } = pending;
      pending = null;
      modal.hide();
      form.dataset.confirmed = '1';
      if (form.requestSubmit) form.requestSubmit(submitter && form.contains(submitter) ? submitter : undefined);
      else form.submit();
    });
    modalEl.addEventListener('hidden.bs.modal', () => { pending = null; });
  }

  /* ---------- Evita envio duplicado (toque duplo) ---------- */
  document.addEventListener('submit', event => {
    const form = event.target;
    if (event.defaultPrevented || (form.method || 'get').toLowerCase() !== 'post' || form.id === 'christmas-decoration-form') return;
    if (form.dataset.submitting === '1') { event.preventDefault(); return; }
    form.dataset.submitting = '1';
    const btn = event.submitter || form.querySelector('button[type="submit"], button:not([type])');
    if (btn) {
      btn.classList.add('is-loading');
      setTimeout(() => { btn.disabled = true; }, 0);
    }
    // Se a navegação não ocorrer (ex.: download), libera após alguns segundos.
    setTimeout(() => {
      delete form.dataset.submitting;
      if (btn) { btn.disabled = false; btn.classList.remove('is-loading'); }
    }, 8000);
  });
  window.addEventListener('pageshow', e => {
    if (e.persisted) document.querySelectorAll('form[data-submitting]').forEach(f => {
      delete f.dataset.submitting;
      f.querySelectorAll('.is-loading').forEach(b => { b.disabled = false; b.classList.remove('is-loading'); });
    });
  });

  /* ---------- Seletor de data em botão: abre o calendário nativo ---------- */
  document.querySelectorAll('.date-picker').forEach(wrapper => {
    const input = wrapper.querySelector('input[type="date"]');
    if (!input) return;
    wrapper.addEventListener('click', event => {
      if (event.target !== input && input.showPicker) { try { input.showPicker(); } catch (e) { input.focus(); } }
    });
  });

  /* ---------- Filtros que enviam sozinhos ---------- */
  document.querySelectorAll('[data-autosubmit]').forEach(el => {
    el.addEventListener('change', () => el.form && el.form.requestSubmit());
  });
});
