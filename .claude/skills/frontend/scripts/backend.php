<?php
/**
 * Create the paragraph or block types and fields one component needs.
 *
 * Never changes or deletes what exists: an existing type or field is reused, a missing one is
 * added. Anything that would need a change (a field name already used with another type) is a
 * conflict, and then nothing at all is written.
 *
 * Not run directly. backend.py prepends $cfg (decoded from JSON) and runs this file through
 * `drush php:eval`. $cfg keys:
 *   spec        the backend spec (see backend.py)
 *   dryRun      true to report the plan and write nothing
 *   host        {"bundle": node type, "field": paragraph field} to allow the top paragraph in,
 *               or empty to detect
 *   export      true to write the touched config items to the config folder
 *   exportDir   config folder relative to the Drupal root, or empty to choose from candidates
 *   candidates  [{"dir": relative to the Drupal root, "uuid": site uuid in system.site.yml}]
 *
 *   inspect     true to only read: list the paragraph and block types (or inspectTypes) with
 *               their fields, view modes, where they are allowed and how much content exists
 *
 * Prints one JSON object: plan, conflicts, warnings, config (touched names), exportDir, exported.
 */

$etm = \Drupal::entityTypeManager();
$mh = \Drupal::moduleHandler();

if (!empty($cfg['inspect'])) {
  $want = $cfg['inspectTypes'] ?? [];
  $efm = \Drupal::service('entity_field.manager');
  $bundle_info = \Drupal::service('entity_type.bundle.info');
  $hosts = [];
  foreach ($bundle_info->getBundleInfo('node') as $nb => $ni) {
    foreach ($efm->getFieldDefinitions('node', $nb) as $fname => $fdef) {
      if ($fdef->getType() === 'entity_reference_revisions' && $fdef->getSetting('target_type') === 'paragraph') {
        $hs = $fdef->getSetting('handler_settings') ?: [];
        $hosts[] = ['where' => "node.$nb.$fname", 'targets' => array_values($hs['target_bundles'] ?? []), 'negate' => !empty($hs['negate'])];
      }
    }
  }
  $out = [];
  foreach (['paragraph', 'block_content'] as $etype) {
    if (!$etm->hasDefinition($etype)) {
      continue;
    }
    foreach ($bundle_info->getBundleInfo($etype) as $bundle => $info) {
      if ($want && !in_array($bundle, $want, TRUE)) {
        continue;
      }
      $fields = [];
      foreach ($efm->getFieldDefinitions($etype, $bundle) as $name => $def) {
        if (strpos($name, 'field_') !== 0 && $name !== 'body') {
          continue;
        }
        $st = $def->getFieldStorageDefinition();
        $f = ['name' => $name, 'type' => $def->getType(), 'label' => (string) $def->getLabel(),
          'required' => $def->isRequired(), 'cardinality' => $st->getCardinality()];
        if ($tt = $def->getSetting('target_type')) {
          $f['target'] = $tt;
          $tb = $def->getSetting('handler_settings')['target_bundles'] ?? [];
          if ($tb) {
            $f['bundles'] = array_values($tb);
          }
        }
        if (strpos($def->getType(), 'list_') === 0) {
          $f['allowed'] = $st->getSetting('allowed_values');
        }
        $fields[] = $f;
      }
      $entry = ['entity' => $etype, 'type' => $bundle, 'label' => (string) $info['label'], 'fields' => $fields,
        'viewModes' => array_keys(\Drupal::service('entity_display.repository')->getViewModeOptionsByBundle($etype, $bundle))];
      if ($etype === 'paragraph') {
        $entry['allowedIn'] = array_values(array_map(function ($h) { return $h['where']; }, array_filter($hosts, function ($h) use ($bundle) {
          return !$h['targets'] ? !$h['negate'] : ($h['negate'] xor in_array($bundle, $h['targets'], TRUE));
        })));
      }
      $entry['count'] = (int) $etm->getStorage($etype)->getQuery()->accessCheck(FALSE)->condition('type', $bundle)->count()->execute();
      $out[] = $entry;
    }
  }
  echo json_encode(['inspect' => $out]) . PHP_EOL;
  return;
}
$dry = !empty($cfg['dryRun']);
$spec = $cfg['spec'];
$kind = $spec['kind'] ?? 'paragraph';
$types = $spec['types'];
$last = end($types);
$top = $spec['top'] ?? $last['type'];

$plan = [];
$conflicts = [];
$warnings = [];
$touched = [];

$media_bundle = NULL;
if ($mh->moduleExists('media') && $etm->hasDefinition('media_type')) {
  foreach (['image', 'svg', 'illustration'] as $candidate) {
    if ($etm->getStorage('media_type')->load($candidate)) {
      $media_bundle = $candidate;
      break;
    }
  }
}

$entity_of = function (array $t) use ($kind, $top) {
  if (!empty($t['entity'])) {
    return $t['entity'];
  }
  return ($kind === 'block' && $t['type'] === $top) ? 'block_content' : 'paragraph';
};

$bundle_entity = ['paragraph' => 'paragraphs_type', 'block_content' => 'block_content_type'];
$bundle_config = ['paragraph' => 'paragraphs.paragraphs_type.', 'block_content' => 'block_content.type.'];

$storage_def = function (array $f) use ($media_bundle) {
  $type = $f['type'];
  switch ($type) {
    case 'string':
      return ['type' => 'string', 'settings' => ['max_length' => 255]];

    case 'string_long':
    case 'text':
    case 'text_long':
    case 'text_with_summary':
    case 'boolean':
    case 'integer':
    case 'link':
      return ['type' => $type, 'settings' => []];

    case 'list_string':
      return ['type' => 'list_string', 'settings' => ['allowed_values' => $f['allowed'] ?? []]];

    case 'image':
      if ($media_bundle && ($f['media'] ?? TRUE)) {
        return ['type' => 'entity_reference', 'settings' => ['target_type' => 'media'],
          'field' => ['handler' => 'default:media', 'handler_settings' => ['target_bundles' => [$media_bundle => $media_bundle]]]];
      }
      return ['type' => 'image', 'settings' => [], 'field' => ['file_extensions' => 'png gif jpg jpeg svg webp']];

    case 'paragraphs':
      $targets = [];
      $drag = [];
      foreach (array_values((array) ($f['target'] ?? [])) as $i => $t) {
        $targets[$t] = $t;
        $drag[$t] = ['enabled' => TRUE, 'weight' => $i];
      }
      return ['type' => 'entity_reference_revisions', 'settings' => ['target_type' => 'paragraph'],
        'field' => ['handler' => 'default:paragraph', 'handler_settings' => [
          'target_bundles' => $targets, 'negate' => 0, 'target_bundles_drag_drop' => $drag]]];

    case 'taxonomy':
      $vocab = $f['target'] ?? 'tags';
      return ['type' => 'entity_reference', 'settings' => ['target_type' => 'taxonomy_term'],
        'field' => ['handler' => 'default:taxonomy_term', 'handler_settings' => ['target_bundles' => [$vocab => $vocab]]]];
  }
  throw new \Exception('unknown field type ' . $type);
};

$widget_for = function (string $type, array $settings) use ($mh) {
  $widgets = \Drupal::service('plugin.manager.field.widget');
  if ($type === 'entity_reference_revisions') {
    return $widgets->hasDefinition('paragraphs') ? 'paragraphs' : 'entity_reference_paragraphs';
  }
  if ($type === 'entity_reference' && ($settings['target_type'] ?? '') === 'media') {
    return $mh->moduleExists('media_library') ? 'media_library_widget' : 'entity_reference_autocomplete';
  }
  if ($type === 'entity_reference' && ($settings['target_type'] ?? '') === 'taxonomy_term') {
    return 'options_select';
  }
  return \Drupal::service('plugin.manager.field.field_type')->getDefinition($type)['default_widget'] ?? NULL;
};

$formatter_for = function (string $type, array $settings) {
  if ($type === 'entity_reference' && ($settings['target_type'] ?? '') === 'media') {
    return 'entity_reference_entity_view';
  }
  return \Drupal::service('plugin.manager.field.field_type')->getDefinition($type)['default_formatter'] ?? NULL;
};

// Phase 1: plan, with no writes.
$todo_bundles = [];
$todo_fields = [];
foreach ($types as $t) {
  $etype = $entity_of($t);
  if (!$etm->hasDefinition($etype)) {
    $conflicts[] = "$etype entities are not available on this site (module not enabled)";
    continue;
  }
  if ($etm->getStorage($bundle_entity[$etype])->load($t['type'])) {
    $plan[] = ['action' => 'reuse', 'what' => "$etype type {$t['type']}"];
  }
  else {
    $plan[] = ['action' => 'create', 'what' => "$etype type {$t['type']}"];
    $todo_bundles[] = [$etype, $t];
  }
  foreach ($t['fields'] ?? [] as $i => $f) {
    try {
      $def = $storage_def($f);
    }
    catch (\Exception $e) {
      $conflicts[] = $e->getMessage();
      continue;
    }
    if ($f['type'] === 'link' && !$mh->moduleExists('link')) {
      $conflicts[] = "{$f['name']}: the link module is not enabled";
      continue;
    }
    $storage = \Drupal\field\Entity\FieldStorageConfig::loadByName($etype, $f['name']);
    $new_storage = FALSE;
    if ($storage) {
      $same = $storage->getType() === $def['type']
        && (empty($def['settings']['target_type']) || $storage->getSetting('target_type') === $def['settings']['target_type']);
      if (!$same) {
        $conflicts[] = "$etype field {$f['name']} already exists as " . $storage->getType()
          . ($storage->getSetting('target_type') ? ' (' . $storage->getSetting('target_type') . ')' : '')
          . ", not {$def['type']}. Use another field name.";
        continue;
      }
      if ($def['type'] === 'list_string') {
        $have = $storage->getSetting('allowed_values');
        $missing = array_diff(array_keys($f['allowed'] ?? []), array_keys($have));
        if ($missing) {
          $warnings[] = "{$f['name']} already exists; its allowed values do not include " . implode(', ', $missing) . ' (kept as they are)';
        }
      }
    }
    else {
      $new_storage = TRUE;
    }
    $field = \Drupal\field\Entity\FieldConfig::loadByName($etype, $t['type'], $f['name']);
    if ($field) {
      $plan[] = ['action' => 'reuse', 'what' => "field {$t['type']}.{$f['name']}"];
      continue;
    }
    $plan[] = ['action' => 'create', 'what' => "field {$t['type']}.{$f['name']} ({$f['type']}" . ($new_storage ? ', new storage' : ', existing storage') . ')'];
    $todo_fields[] = [$etype, $t['type'], $f, $def, $new_storage, $i];
  }
}

$top_entity = NULL;
foreach ($types as $t) {
  if ($t['type'] === $top) {
    $top_entity = $entity_of($t);
  }
}

$host_change = NULL;
if ($top_entity === 'paragraph') {
  $host = $cfg['host'] ?? [];
  $candidates = [];
  foreach (\Drupal::service('entity_type.bundle.info')->getBundleInfo('node') as $bundle => $info) {
    foreach (\Drupal::service('entity_field.manager')->getFieldDefinitions('node', $bundle) as $name => $fdef) {
      if ($fdef->getType() !== 'entity_reference_revisions' || $fdef->getSetting('target_type') !== 'paragraph'
          || !($fdef instanceof \Drupal\field\FieldConfigInterface)) {
        continue;
      }
      if (!empty($host['bundle']) && ($bundle !== $host['bundle'] || (!empty($host['field']) && $name !== $host['field']))) {
        continue;
      }
      $candidates[] = $fdef;
    }
  }
  $allows = function ($fdef) use ($top) {
    $hs = $fdef->getSetting('handler_settings') ?: [];
    $targets = $hs['target_bundles'] ?? [];
    $negate = !empty($hs['negate']);
    if (!$targets) {
      return !$negate;
    }
    return $negate ? !isset($targets[$top]) : isset($targets[$top]);
  };
  $already = array_filter($candidates, $allows);
  if ($already) {
    $f0 = reset($already);
    $plan[] = ['action' => 'reuse', 'what' => "$top is already allowed in node." . $f0->getTargetBundle() . '.' . $f0->getName()];
  }
  elseif ($candidates) {
    usort($candidates, function ($a, $b) {
      return count($b->getSetting('handler_settings')['target_bundles'] ?? []) <=> count($a->getSetting('handler_settings')['target_bundles'] ?? []);
    });
    $host_change = $candidates[0];
    $plan[] = ['action' => 'change', 'what' => "allow $top in node." . $host_change->getTargetBundle() . '.' . $host_change->getName()];
  }
  else {
    $warnings[] = 'no node paragraph field found to place the component in; set testNodes.contentType and testNodes.paragraphField';
  }
}
elseif ($top_entity === 'block_content') {
  if (!$mh->moduleExists('layout_builder')) {
    $warnings[] = 'layout_builder is not enabled, so the block can only be placed through the block layout';
  }
}

$perm_changes = [];
if ($mh->moduleExists('paragraphs_type_permissions')) {
  $all_perms = \Drupal::service('user.permissions')->getPermissions();
  foreach ($types as $t) {
    if ($entity_of($t) !== 'paragraph') {
      continue;
    }
    $perm = 'view paragraph content ' . $t['type'];
    foreach (['anonymous', 'authenticated'] as $rid) {
      $role = $etm->getStorage('user_role')->load($rid);
      if ($role && !$role->hasPermission($perm)) {
        $perm_changes[] = [$rid, $perm];
        $plan[] = ['action' => 'change', 'what' => "grant '$perm' to $rid"];
      }
    }
  }
  unset($all_perms);
}

$export_dir = '';
if (!empty($cfg['export'])) {
  $export_dir = $cfg['exportDir'] ?? '';
  if (!$export_dir) {
    $sync = \Drupal\Core\Site\Settings::get('config_sync_directory');
    $abs = function ($rel) {
      $p = (strpos($rel, '/') === 0) ? $rel : DRUPAL_ROOT . '/' . $rel;
      return realpath($p) ?: $p;
    };
    $sync_abs = $sync ? $abs($sync) : NULL;
    $uuid = \Drupal::config('system.site')->get('uuid');
    $by_uuid = [];
    foreach ($cfg['candidates'] ?? [] as $c) {
      if ($sync_abs && $abs($c['dir']) === $sync_abs) {
        $export_dir = $c['dir'];
        break;
      }
      if ($uuid && ($c['uuid'] ?? '') === $uuid) {
        $by_uuid[] = $c['dir'];
      }
    }
    if (!$export_dir && count($by_uuid) === 1) {
      $export_dir = $by_uuid[0];
    }
    if (!$export_dir && count($cfg['candidates'] ?? []) === 1) {
      $export_dir = $cfg['candidates'][0]['dir'];
    }
    if (!$export_dir) {
      $warnings[] = 'config was not exported: no single config folder in git matches this site. Set backend.configDir in .claude/frontend.config.json, or run drush config:export.';
    }
  }
}

$result = ['plan' => $plan, 'conflicts' => $conflicts, 'warnings' => $warnings, 'top' => $top,
  'topEntity' => $top_entity, 'mediaBundle' => $media_bundle, 'exportDir' => $export_dir, 'dryRun' => $dry];

if ($dry || $conflicts) {
  $result['config'] = [];
  $result['exported'] = [];
  echo json_encode($result) . PHP_EOL;
  return;
}

// Phase 2: apply.
foreach ($todo_bundles as [$etype, $t]) {
  $values = ['id' => $t['type'], 'label' => $t['label'] ?? ucfirst(str_replace('_', ' ', $t['type']))];
  if ($etype === 'block_content') {
    $values['revision'] = TRUE;
  }
  $etm->getStorage($bundle_entity[$etype])->create($values)->save();
  $touched[] = $bundle_config[$etype] . $t['type'];
}

$repo = \Drupal::service('entity_display.repository');
foreach ($todo_fields as [$etype, $bundle, $f, $def, $new_storage, $weight]) {
  $sname = $etype . '.' . $f['name'];
  if ($new_storage) {
    $cardinality = $f['cardinality'] ?? ($f['type'] === 'paragraphs' ? -1 : 1);
    \Drupal\field\Entity\FieldStorageConfig::create([
      'field_name' => $f['name'],
      'entity_type' => $etype,
      'type' => $def['type'],
      'cardinality' => $cardinality,
      'settings' => $def['settings'],
    ])->save();
    $touched[] = 'field.storage.' . $sname;
  }
  \Drupal\field\Entity\FieldConfig::create([
    'field_name' => $f['name'],
    'entity_type' => $etype,
    'bundle' => $bundle,
    'label' => $f['label'] ?? ucfirst(str_replace(['field_', '_'], ['', ' '], $f['name'])),
    'required' => !empty($f['required']),
    'description' => $f['description'] ?? '',
    'settings' => $def['field'] ?? [],
  ])->save();
  $touched[] = "field.field.$etype.$bundle." . $f['name'];

  $widget = $widget_for($def['type'], $def['settings']);
  $form = $repo->getFormDisplay($etype, $bundle, 'default');
  $form->setComponent($f['name'], array_filter(['type' => $widget, 'weight' => $weight]))->save();
  $touched[] = "core.entity_form_display.$etype.$bundle.default";

  $formatter = $formatter_for($def['type'], $def['settings']);
  $view = $repo->getViewDisplay($etype, $bundle, 'default');
  $view->setComponent($f['name'], array_filter(['type' => $formatter, 'label' => 'hidden', 'weight' => $weight]))->save();
  $touched[] = "core.entity_view_display.$etype.$bundle.default";
}

if ($host_change) {
  $hs = $host_change->getSetting('handler_settings') ?: [];
  if (!empty($hs['negate'])) {
    unset($hs['target_bundles'][$top]);
  }
  else {
    $hs['target_bundles'][$top] = $top;
    if (isset($hs['target_bundles_drag_drop'])) {
      $hs['target_bundles_drag_drop'][$top] = ['enabled' => TRUE, 'weight' => count($hs['target_bundles_drag_drop'])];
    }
  }
  $host_change->setSetting('handler_settings', $hs)->save();
  $touched[] = 'field.field.node.' . $host_change->getTargetBundle() . '.' . $host_change->getName();
}

foreach ($perm_changes as [$rid, $perm]) {
  user_role_grant_permissions($rid, [$perm]);
  $touched[] = 'user.role.' . $rid;
}

$touched = array_values(array_unique($touched));
$exported = [];
if ($export_dir) {
  $dir = (strpos($export_dir, '/') === 0) ? $export_dir : DRUPAL_ROOT . '/' . $export_dir;
  $source = \Drupal::hasService('config.storage.export') ? \Drupal::service('config.storage.export') : \Drupal::service('config.storage');
  $files = new \Drupal\Core\Config\FileStorage($dir);
  foreach ($touched as $name) {
    $data = $source->read($name);
    if ($data !== FALSE) {
      $files->write($name, $data);
      $exported[] = $name;
    }
  }
}

$result['config'] = $touched;
$result['exported'] = $exported;
echo json_encode($result) . PHP_EOL;
