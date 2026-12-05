/* EduPulse AI — Shared Interactive Utilities */

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

function showSmartToast(message, icon = 'bi-check-circle-fill text-info') {
    let container = document.getElementById('smartToastContainer');
    if (!container) {
        container = document.createElement('div');
        container.id = 'smartToastContainer';
        container.className = 'smart-toast-container';
        document.body.appendChild(container);
    }
    const toast = document.createElement('div');
    toast.className = 'smart-toast';
    toast.innerHTML = `<i class="bi ${icon}"></i><span>${message}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateY(8px)';
        toast.style.transition = 'all 0.25s ease';
        setTimeout(() => toast.remove(), 260);
    }, 2600);
}

function getWishlistIds() {
    try {
        return JSON.parse(localStorage.getItem('edupulse_wishlist') || '[]');
    } catch {
        return [];
    }
}

function saveWishlistIds(ids) {
    try {
        localStorage.setItem('edupulse_wishlist', JSON.stringify(ids));
    } catch {
        // Ignore storage errors in private browsing
    }
}

function syncWishlistButtons() {
    const saved = new Set(getWishlistIds());
    document.querySelectorAll('.wishlist-btn[data-course-id]').forEach(btn => {
        const id = btn.dataset.courseId;
        const active = saved.has(id);
        btn.classList.toggle('wishlisted', active);
        const icon = btn.querySelector('i');
        if (icon) {
            icon.className = active ? 'bi bi-heart-fill' : 'bi bi-heart';
        }
        const label = btn.querySelector('.wishlist-label');
        if (label) {
            label.textContent = active ? 'Saved to wishlist' : 'Add to wishlist';
        }
    });
    const badge = document.getElementById('wishlistCountBadge');
    if (badge) {
        badge.textContent = saved.size;
        badge.classList.toggle('d-none', saved.size === 0);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    // 1. Mobile sidebar drawer
    const sidebar = document.getElementById('appSidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    const toggleBtn = document.getElementById('sidebarToggleBtn');

    if (toggleBtn && sidebar && backdrop) {
        const toggleDrawer = () => {
            sidebar.classList.toggle('open');
            backdrop.classList.toggle('show');
        };
        toggleBtn.addEventListener('click', toggleDrawer);
        backdrop.addEventListener('click', toggleDrawer);
    }

    // 2. Promo topbar dismiss
    const promoBar = document.getElementById('promoTopbar');
    const promoCloseBtn = document.getElementById('promoCloseBtn');
    if (promoBar) {
        if (sessionStorage.getItem('edupulse_promo_dismissed') === '1') {
            promoBar.classList.add('d-none');
        }
        if (promoCloseBtn) {
            promoCloseBtn.addEventListener('click', () => {
                promoBar.classList.add('d-none');
                sessionStorage.setItem('edupulse_promo_dismissed', '1');
            });
        }
    }

    // 3. Wishlist heart toggle (synchronized across card & quick-preview popover)
    syncWishlistButtons();
    document.addEventListener('click', (e) => {
        const btn = e.target.closest('.wishlist-btn[data-course-id]');
        if (!btn) return;
        e.preventDefault();
        e.stopPropagation();

        const id = btn.dataset.courseId;
        const title = btn.dataset.courseTitle || 'Course';
        let list = getWishlistIds();
        if (list.includes(id)) {
            list = list.filter(x => x !== id);
            showSmartToast(`Removed "${title}" from wishlist`, 'bi-heart text-secondary');
        } else {
            list.push(id);
            showSmartToast(`Saved "${title}" to your wishlist`, 'bi-heart-fill text-danger');
        }
        saveWishlistIds(list);
        syncWishlistButtons();
    });

    // 4. Interactive Hero Slide Switcher
    const heroSlides = [
        {
            title: 'Smart Education Platform: Learn &amp; Master',
            subtitle: 'Master AI, Web Engineering, Algorithms &amp; Data Systems with an interactive Gemini AI Tutor, instant-feedback quizzes, and adaptive study tracks.',
            ctaText: 'Start Learning Now',
        },
        {
            title: 'AI Study Tutor &amp; Instant Assessments',
            subtitle: 'Ask tough questions 24/7, get step-by-step explanations, and practice with AI-generated quizzes tailored to your weak topics.',
            ctaText: 'Explore AI Features',
        },
        {
            title: 'Track Real-Time Progress &amp; Mastery',
            subtitle: 'Unified dashboards for Students, Faculty, and Admins with smart attendance, interactive Chart.js analytics, and verified course completion.',
            ctaText: 'Browse All Courses',
        }
    ];
    const heroTitleEl = document.getElementById('heroSlideTitle');
    const heroSubEl = document.getElementById('heroSlideSubtitle');
    const heroCtaEl = document.getElementById('heroSlideCtaText');
    const heroDots = document.querySelectorAll('.hero-slide-dot');
    if (heroTitleEl && heroDots.length) {
        let currentSlide = 0;
        const setHeroSlide = (idx) => {
            currentSlide = idx % heroSlides.length;
            const slide = heroSlides[currentSlide];
            heroTitleEl.innerHTML = slide.title;
            if (heroSubEl) heroSubEl.innerHTML = slide.subtitle;
            if (heroCtaEl) heroCtaEl.textContent = slide.ctaText;
            heroDots.forEach((d, i) => d.classList.toggle('active', i === currentSlide));
        };
        heroDots.forEach(dot => {
            dot.addEventListener('click', () => setHeroSlide(Number(dot.dataset.slide || 0)));
        });
        setInterval(() => setHeroSlide((currentSlide + 1) % heroSlides.length), 6500);
    }

    // 5. Interactive Category Filter Tabs on Landing Page
    const tabBtns = document.querySelectorAll('.category-tab-btn[data-filter-cat]');
    const filterCards = document.querySelectorAll('.catalog-filter-item');
    const loadMoreBtn = document.getElementById('catalogLoadMoreBtn');
    let showAllCatalog = false;

    function applyCatalogFilter(selectedCat) {
        let visibleCount = 0;
        let matchingCount = 0;
        filterCards.forEach(card => {
            const cat = card.dataset.category || '';
            const featured = card.dataset.featured === '1';
            const matches = selectedCat === 'all'
                || (selectedCat === 'featured' && featured)
                || cat === selectedCat;
            if (matches) {
                matchingCount++;
                const shouldShow = showAllCatalog || visibleCount < 4;
                card.classList.toggle('d-none', !shouldShow);
                if (shouldShow) visibleCount++;
            } else {
                card.classList.add('d-none');
            }
        });
        if (loadMoreBtn) {
            loadMoreBtn.classList.toggle('d-none', matchingCount <= 4 || showAllCatalog);
        }
        const emptyMsg = document.getElementById('catalogFilterEmpty');
        if (emptyMsg) {
            emptyMsg.classList.toggle('d-none', matchingCount > 0);
        }
    }

    if (tabBtns.length && filterCards.length) {
        let activeCat = 'all';
        applyCatalogFilter(activeCat);
        tabBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                tabBtns.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                activeCat = btn.dataset.filterCat;
                showAllCatalog = false;
                applyCatalogFilter(activeCat);
            });
        });
        if (loadMoreBtn) {
            loadMoreBtn.addEventListener('click', () => {
                showAllCatalog = true;
                applyCatalogFilter(activeCat);
            });
        }
    }

    // 6. Quick Preview Modal (for Info button / mobile tap)
    const previewModalEl = document.getElementById('courseQuickPreviewModal');
    if (previewModalEl && typeof bootstrap !== 'undefined') {
        const bsModal = new bootstrap.Modal(previewModalEl);
        document.addEventListener('click', (e) => {
            const trigger = e.target.closest('.quick-preview-trigger');
            if (!trigger) return;
            e.preventDefault();
            document.getElementById('qpTitle').textContent = trigger.dataset.title || '';
            document.getElementById('qpCategory').textContent = trigger.dataset.category || 'Course';
            document.getElementById('qpLevel').textContent = trigger.dataset.level || '';
            document.getElementById('qpDuration').textContent = trigger.dataset.duration || '';
            document.getElementById('qpLessons').textContent = trigger.dataset.lessons || '';
            document.getElementById('qpTeacher').textContent = trigger.dataset.teacher || '';
            document.getElementById('qpDesc').textContent = trigger.dataset.desc || '';
            document.getElementById('qpActionBtn').href = trigger.dataset.url || '#';
            document.getElementById('qpActionBtn').textContent = trigger.dataset.cta || 'View Course';

            const topicsWrap = document.getElementById('qpTopics');
            topicsWrap.innerHTML = '';
            const topics = (trigger.dataset.topics || '').split(',').map(t => t.trim()).filter(Boolean);
            topics.slice(0, 4).forEach(t => {
                const li = document.createElement('li');
                li.className = 'small text-secondary mb-1';
                li.innerHTML = `<i class="bi bi-check-circle-fill text-primary me-2"></i>${t}`;
                topicsWrap.appendChild(li);
            });
            bsModal.show();
        });
    }

    // 7. Lesson completion AJAX toggle
    const lessonToggleBtn = document.getElementById('lessonCompleteToggleBtn');
    if (lessonToggleBtn) {
        lessonToggleBtn.addEventListener('click', async () => {
            const url = lessonToggleBtn.dataset.url;
            const csrftoken = getCookie('csrftoken');
            lessonToggleBtn.disabled = true;
            try {
                const res = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'X-CSRFToken': csrftoken,
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                });
                if (!res.ok) throw new Error('Request failed');
                const data = await res.json();
                const bar = document.getElementById('courseProgressBar');
                const pctText = document.getElementById('courseProgressText');
                if (bar) bar.style.width = `${data.progress_percent}%`;
                if (pctText) pctText.textContent = `${data.progress_percent}%`;

                if (data.completed) {
                    lessonToggleBtn.classList.remove('btn-primary-smart');
                    lessonToggleBtn.classList.add('btn-teal');
                    lessonToggleBtn.innerHTML = '<i class="bi bi-check-circle-fill me-1"></i> Completed';
                    showSmartToast('Lesson marked as completed!', 'bi-check-circle-fill text-success');
                } else {
                    lessonToggleBtn.classList.remove('btn-teal');
                    lessonToggleBtn.classList.add('btn-primary-smart');
                    lessonToggleBtn.innerHTML = '<i class="bi bi-check2-circle me-1"></i> Mark Complete';
                }
                const sidebarBadge = document.getElementById(`lesson-status-${lessonToggleBtn.dataset.lessonId}`);
                if (sidebarBadge) {
                    sidebarBadge.innerHTML = data.completed
                        ? '<i class="bi bi-check-circle-fill text-success"></i>'
                        : '<i class="bi bi-circle text-muted"></i>';
                }
            } catch (err) {
                console.error(err);
            } finally {
                lessonToggleBtn.disabled = false;
            }
        });
    }
});
