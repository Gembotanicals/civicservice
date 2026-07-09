# Enabling the scheduled build + deploy

`deploy.yml` here is the GitHub Actions workflow that rebuilds the site and
publishes it to GitHub Pages daily. It's parked in `ci/` because it couldn't be
pushed with a token that lacks the `workflow` scope.

To activate it, move it into place:

    mkdir -p .github/workflows
    git mv ci/deploy.yml .github/workflows/deploy.yml
    git commit -m "Enable Pages deploy workflow"
    git push

(Do this from your own machine, or with a token that has the `workflow` scope.)
Then in the repo: Settings → Pages → Source = GitHub Actions.
