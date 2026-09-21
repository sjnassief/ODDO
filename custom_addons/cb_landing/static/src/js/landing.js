/**
 * CareerBook landing page — progressive enhancement only.
 *
 * Plain ES5-compatible script, no framework and no build step: the page must
 * render and be fully navigable with JavaScript disabled or still loading.
 * Everything here is an enhancement on top of a page that already works.
 */
(function () {
    "use strict";

    function ready(fn) {
        if (document.readyState !== "loading") {
            fn();
        } else {
            document.addEventListener("DOMContentLoaded", fn);
        }
    }

    ready(function () {
        // ----------------------------------------------------------
        // Sticky nav — condense once the hero is behind us.
        // ----------------------------------------------------------
        var nav = document.getElementById("cb-nav");
        if (nav) {
            var onScroll = function () {
                if (window.scrollY > 24) {
                    nav.classList.add("cb-nav--scrolled");
                } else {
                    nav.classList.remove("cb-nav--scrolled");
                }
            };
            // `passive` keeps scrolling smooth on touch devices.
            window.addEventListener("scroll", onScroll, { passive: true });
            onScroll();
        }

        // ----------------------------------------------------------
        // Mobile menu
        // ----------------------------------------------------------
        var burger = document.querySelector(".js-cb-burger");
        var mobile = document.querySelector(".js-cb-mobile");
        if (burger && mobile) {
            var setOpen = function (open) {
                mobile.classList.toggle("cb-nav__mobile--open", open);
                burger.classList.toggle("cb-nav__burger--open", open);
                burger.setAttribute("aria-expanded", open ? "true" : "false");
            };
            burger.addEventListener("click", function () {
                setOpen(!mobile.classList.contains("cb-nav__mobile--open"));
            });
            // Close after picking a destination, or the menu covers it.
            mobile.addEventListener("click", function (ev) {
                if (ev.target.tagName === "A") {
                    setOpen(false);
                }
            });
        }

        // ----------------------------------------------------------
        // Smooth anchor scrolling, offset for the sticky header.
        // ----------------------------------------------------------
        var reduceMotion = window.matchMedia &&
            window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        document.querySelectorAll('a[href^="#"]').forEach(function (link) {
            link.addEventListener("click", function (ev) {
                var id = link.getAttribute("href");
                if (!id || id === "#") {
                    return;
                }
                var target = document.querySelector(id);
                if (!target) {
                    return;
                }
                ev.preventDefault();
                var offset = nav ? nav.offsetHeight + 12 : 0;
                var top =
                    target.getBoundingClientRect().top + window.scrollY - offset;
                window.scrollTo({
                    top: top,
                    behavior: reduceMotion ? "auto" : "smooth",
                });
            });
        });

        // ----------------------------------------------------------
        // Request Access modal (placeholder until the flow is defined)
        // ----------------------------------------------------------
        var modal = document.querySelector(".js-cb-modal");
        if (modal) {
            var lastFocus = null;

            var openModal = function (trigger) {
                lastFocus = trigger || document.activeElement;
                modal.removeAttribute("hidden");
                document.body.style.overflow = "hidden";
                var close = modal.querySelector(".cb-modal__x");
                if (close) {
                    close.focus();
                }
            };
            var closeModal = function () {
                modal.setAttribute("hidden", "hidden");
                document.body.style.overflow = "";
                // Returning focus to the trigger keeps keyboard navigation
                // from jumping back to the top of the document.
                if (lastFocus && lastFocus.focus) {
                    lastFocus.focus();
                }
            };

            document.querySelectorAll(".js-cb-request").forEach(function (btn) {
                btn.addEventListener("click", function () {
                    openModal(btn);
                });
            });
            modal.querySelectorAll(".js-cb-modal-close").forEach(function (el) {
                el.addEventListener("click", closeModal);
            });
            document.addEventListener("keydown", function (ev) {
                if (ev.key === "Escape" && !modal.hasAttribute("hidden")) {
                    closeModal();
                }
            });
        }

        // ----------------------------------------------------------
        // Reveal-on-scroll. Guarded by IntersectionObserver support and by
        // the reduced-motion preference; without either, elements are simply
        // visible from the start.
        // ----------------------------------------------------------
        var revealables = document.querySelectorAll(
            ".cb-card, .cb-benefit, .cb-audience__item, .cb-compare__row"
        );

        if (!("IntersectionObserver" in window) || reduceMotion) {
            revealables.forEach(function (el) {
                el.classList.add("cb-in");
            });
            return;
        }

        var observer = new IntersectionObserver(
            function (entries) {
                entries.forEach(function (entry) {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("cb-in");
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
        );

        revealables.forEach(function (el) {
            el.classList.add("cb-reveal");
            observer.observe(el);
        });
    });
})();
