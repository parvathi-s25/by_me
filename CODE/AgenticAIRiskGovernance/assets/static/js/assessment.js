// Assessment page: file checks, list of systems, progress state. All log text is inserted with textContent.
(function () {
    'use strict';
    var MAX_BYTES = 25 * 1024 * 1024, MIN_DECISIONS = 100;
    var byId = function (id) { return document.getElementById(id); };
    var form = byId('assessment-form'), fileInput = byId('log-file');
    var samples = Array.from(document.querySelectorAll('[name=sample]')), useProfile = byId('use-sample-profile');
    var info = byId('file-info'), systemsBox = byId('systems'), domain = byId('domain'), run = byId('run');
    var maxSystems = Number(form.dataset.maxSystems), latestRead = 0;

    function show(text, isError) {
        info.hidden = !text;
        info.textContent = text || '';
        info.classList.toggle('error', Boolean(isError));
    }

    function chosenSample() {
        var checked = samples.find(function (radio) { return radio.checked; });
        return checked ? checked.value : '';
    }

    function askDomain(ask) {
        byId('domain-block').hidden = !ask;
        domain.disabled = !ask;
        domain.required = ask;
    }

    // Only system and action names are sent, never the log itself. If this fails, the server asks after the upload.
    function checkDomain(systems, thisRead) {
        fetch(form.dataset.previewUrl, {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-CSRFToken': form.elements.csrfmiddlewaretoken.value},
            body: JSON.stringify({systems: systems.slice(0, 200).map(function (s) {
                return {name: s.name, actions: Array.from(s.actions).slice(0, 50)};
            })})
        }).then(function (response) { return response.json(); }).then(function (answer) {
            if (thisRead === latestRead) { askDomain(answer.domain_needed === true); }
        }).catch(function () {});
    }

    function listSystems(systems) {
        systemsBox.textContent = '';
        byId('systems-block').hidden = !systems.length;
        systems.forEach(function (system, index) {
            var label = document.createElement('label'), box = document.createElement('input');
            var text = document.createElement('span'), name = document.createElement('b'), note = document.createElement('small');
            box.type = 'checkbox'; box.name = 'systems'; box.value = system.id; box.checked = index < maxSystems;
            name.textContent = system.name;
            note.textContent = system.id + (system.decisions === undefined ? '' : ', ' + system.decisions + ' decisions') +
                (system.decisions < MIN_DECISIONS ? ' (at least ' + MIN_DECISIONS + ' needed)' : '');
            text.append(name, note);
            label.append(box, text);
            systemsBox.append(label);
        });
        updateButton();
    }

    function updateButton() {
        var boxes = systemsBox.querySelectorAll('input'), chosen = systemsBox.querySelectorAll('input:checked').length;
        run.disabled = boxes.length > 0 && (chosen === 0 || chosen > maxSystems);
        run.lastChild.textContent = chosen > maxSystems ? 'Select at most ' + maxSystems + ' systems' :
            chosen > 1 ? 'Run assessment for ' + chosen + ' systems' : 'Run assessment';
    }

    // Same id rule as the server: BCU001-000104 belongs to BCU-AI-001, otherwise the name is the id.
    function findSystems(text) {
        var found = new Map(), lines = 0;
        text.split(/\r?\n/).forEach(function (line) {
            if (!line.trim()) { return; }
            lines += 1;
            var parts = /^\s*\S+ \S+\s+\w+\s+(\S+)\s+(.*)$/.exec(line);
            if (!parts || /human_override=yes|MODEL_UPDATE/.test(parts[2])) { return; }
            var id = /decision_id=([A-Za-z]+)(\d+)-/.exec(parts[2]);
            var name = parts[1].toLowerCase(), key = id ? id[1].toUpperCase() + '-AI-' + id[2] : name.toUpperCase();
            var entry = found.get(key) || {id: key, name: name, decisions: 0, actions: new Set()};
            var action = /\baction=(\S+)/.exec(parts[2]);
            entry.decisions += 1;
            if (action && entry.actions.size < 50) { entry.actions.add(action[1]); }
            found.set(key, entry);
        });
        return {lines: lines, systems: Array.from(found.values()).sort(function (a, b) { return a.id < b.id ? -1 : 1; })};
    }

    function checkFile(file) {
        if (!/\.(log|txt)$/i.test(file.name)) { return 'Please choose a .log or .txt file.'; }
        if (file.size > MAX_BYTES) { return 'The file is larger than 25 MB.'; }
        return file.size ? '' : 'The file is empty.';
    }

    function readFile() {
        var file = fileInput.files[0], thisRead = ++latestRead;
        askDomain(false);
        if (!file) { show(''); listSystems([]); return; }
        samples.forEach(function (radio) { radio.checked = false; });
        updateSource();
        var problem = checkFile(file);
        if (problem) { fileInput.value = ''; show(problem, true); listSystems([]); return; }
        show('Reading ' + file.name);
        file.text().then(function (text) {
            if (thisRead !== latestRead) { return; }
            var result = findSystems(text);
            var size = file.size < 1048576 ? Math.ceil(file.size / 1024) + ' KB' : (file.size / 1048576).toFixed(1) + ' MB';
            listSystems(result.systems);
            if (!result.systems.length) { show('No decision lines were found in ' + file.name + '.', true); return; }
            show(file.name + ', ' + size + ', ' + result.lines.toLocaleString('en') + ' lines');
            checkDomain(result.systems, thisRead);
        }).catch(function () { show('The file could not be read.', true); });
    }

    function updateSource() {
        var sample = chosenSample();
        fileInput.required = !sample;
        if (useProfile) {
            useProfile.disabled = !sample;
            if (!sample) { useProfile.checked = false; }
        }
    }

    function chooseSample() {
        latestRead += 1;
        fileInput.value = '';
        askDomain(false);
        show('Sample: ' + chosenSample());
        listSystems(JSON.parse(byId('sample-systems').textContent)[chosenSample()]);
        updateSource();
    }

    fileInput.addEventListener('change', readFile);
    systemsBox.addEventListener('change', updateButton);
    samples.forEach(function (radio) { radio.addEventListener('change', chooseSample); });

    var zone = byId('drop-zone');
    ['dragenter', 'dragover'].forEach(function (type) {
        zone.addEventListener(type, function (event) { event.preventDefault(); zone.classList.add('over'); });
    });
    ['dragleave', 'drop'].forEach(function (type) {
        zone.addEventListener(type, function (event) { event.preventDefault(); zone.classList.remove('over'); });
    });
    zone.addEventListener('drop', function (event) {
        if (event.dataTransfer.files.length) { fileInput.files = event.dataTransfer.files; readFile(); }
    });

    function working(on) {
        byId('working').hidden = !on;
        byId('pipeline').classList.toggle('busy', on);
        run.disabled = on;
        if (!on) { updateButton(); }
    }
    form.addEventListener('submit', function () {
        working(true);
        if (window.innerWidth < 992) { byId('pipeline').scrollIntoView(); }
    });
    // After "Back" the browser may restore the page with old field values.
    window.addEventListener('pageshow', function () {
        working(false);
        updateSource();
        if (chosenSample()) { chooseSample(); } else if (fileInput.files.length) { readFile(); }
    });
}());
