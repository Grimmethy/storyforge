# storyforge: test/

<!-- wiki-index:start -->
Back to the [[doc/index/storyforge|repo map]].

## test

- `test/test_app.py` -- It defines five unittest test cases for a Flask app named storyforge, covering health, config, backlog, 404, and index endpoints.
- `test/test_reference.py` -- The file contains Python unit tests validating reference picture handling in StoryForge's shot rendering pipeline.
- `test/test_render_wait_for_job.py` -- Tests for _wait_for_job using a fake clock, fake PromptForge, and a call guard.
- `test/test_slug_unicode.py` -- A Python unittest verifying that slugify and slugify_char produce identical keys for NFC and NFD forms of the same name.
- `test/test_story.py` -- It contains Python unittest test cases for story model expansion, validation, rendering, and review.

## other

- `test/__init__.py` -- an empty file
- `test/async.test.js` -- Node test file exercising voidPromise and voidCall helpers with rejection routing to onError.
<!-- wiki-index:end -->
