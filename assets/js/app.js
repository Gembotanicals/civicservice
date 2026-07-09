// Civic Transparency Kit — small shared front-end helpers.
(function () {
  // News feed: loads a static news.json produced by the pipeline. Aggregation only.
  var feed = document.getElementById('news-feed');
  if (feed) {
    fetch('assets/news.json')
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (items) {
        if (!items || !items.length) {
          feed.innerHTML = '<p class="section-note">No coverage collected yet. Configure <code>news_feed.youtube_rss</code> and run the news pipeline.</p>';
          return;
        }
        feed.innerHTML = items.slice(0, 12).map(function (it) {
          return '<a class="news-item" href="' + it.url + '" rel="nofollow noopener">' +
            '<strong>' + escapeHtml(it.title || 'Untitled') + '</strong>' +
            '<div class="section-note">' + escapeHtml(it.source || '') + ' · ' + escapeHtml(it.date || '') + '</div>' +
            '</a>';
        }).join('');
      })
      .catch(function () {
        feed.innerHTML = '<p class="section-note">Coverage feed unavailable.</p>';
      });
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
})();
