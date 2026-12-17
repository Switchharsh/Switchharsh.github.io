(function () {
    'use strict';

    var scanner = /(?:^|\/)scanner\.html$/.test(location.pathname);
    var sections = {
        'page-title': 'report',
        'main-content': 'report',
        'about': 's1',
        'projects': 's2',
        'experience': 's3',
        'recognition': 's5',
        'awards': 's5',
        'contact': 's6',
        'p-vlm3d': 'f-vlm3d',
        'p-grounding': 'f-grounding',
        'p-translation': 'f-translation'
    };
    var posterSections = {
        'report': 'page-title', 's1': 'about', 's2': 'projects',
        's3': 'experience', 's4': 'projects', 's5': 'recognition', 's6': 'contact',
        'f-vlm3d': 'p-vlm3d', 'f-grounding': 'p-grounding', 'f-translation': 'p-translation'
    };

    function remember(view) {
        try { localStorage.setItem('hk-view', view); } catch (error) {}
    }

    function viewUrl(view) {
        var url = new URL(view === 'scanner' ? 'scanner.html' : 'index.html', location.href);
        url.search = location.search;
        url.searchParams.delete('view');
        if (view === 'poster') url.searchParams.set('view', 'poster');
        var section = location.hash.slice(1);
        var mapping = view === 'scanner' ? sections : posterSections;
        url.hash = mapping[section] || section;
        return url;
    }

    var current = new URL(location.href);
    // An explicit poster link must win even when local storage is unavailable.
    if (!scanner && current.searchParams.get('view') === 'poster') {
        remember('poster');
        current.searchParams.delete('view');
        history.replaceState(null, '', current.pathname + current.search + current.hash);
    } else if (!scanner) {
        var saved;
        try { saved = localStorage.getItem('hk-view'); } catch (error) {}
        if (saved === 'scanner') location.replace(viewUrl('scanner').href);
    }

    document.addEventListener('DOMContentLoaded', function () {
        var links = document.querySelectorAll('[data-view]');
        function updateLinks() {
            links.forEach(function (link) { link.href = viewUrl(link.dataset.view).href; });
        }
        updateLinks();
        window.addEventListener('hashchange', updateLinks);
        links.forEach(function (link) {
            link.addEventListener('click', function () { remember(link.dataset.view); });
        });
    });
})();
