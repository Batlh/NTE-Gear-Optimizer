"""Read-only UI observations, enabled ONLY in the emulator-only CI APK.

The delivered arm64 APK has emulator_test_only=false and never enables this.
The CI-only performance command toggles diagnostic logging, never model/focus/input
values. No user-file persistence or runtime network access is introduced.
"""

import json
from .probe_protocol import encode_probe
from .selector_probe_bounds import selector_probe_view
from pathlib import Path


def input_connection_journal_fields(result, private):
    # Keep raw native probe evidence separate from exportable diagnostics.
    # Explicit numeric observations remain byte-for-value complete.
    from .debug_journal import report_event

    observation = report_event(
        {'event': 'ci_input_connection_result', 'private': private, **result}
    )
    del observation['event']
    return observation


def enable_native_fault_trace(emulator_only, opted_in, enable=None, *, file=None):
    """Native abort callsites only in explicit isolated emulator diagnostics."""
    if emulator_only is not True or opted_in is not True:
        return False
    if enable is None:
        from faulthandler import enable
    if file is None:
        enable(all_threads=True)
    else:
        enable(file=file, all_threads=True)
    return True


def native_class_name(view):
    """Keep the JNI receiver alive through a shared PyJNIus method call.

    PyJNIus 1.7.0 descriptors share a mutable LocalRef. A chained temporary
    can lose its final owner while another thread retargets that descriptor.
    The explicit local keeps this exact Class reference alive until getName
    returns; it does not change focus, input state or the observed value.
    """
    native_class = view.getClass()
    return str(native_class.getName())


def should_defer_snapshot(enabled, gesture):
    return bool(
        enabled and gesture is not None and gesture.get('slop_crossed') is not None
    )


def install_probe(app):
    metadata = json.loads(Path('BUILD_METADATA.json').read_text(encoding='utf-8'))
    if not metadata.get('emulator_test_only'):
        return
    from jnius import autoclass, cast

    activity = autoclass('org.kivy.android.PythonActivity').mActivity
    if not activity.getIntent().getBooleanExtra('nte_ci_test', False):
        return
    # Kivy's ProcessingStream has no fileno. Keep a real private descriptor
    # alive for the process; a native abort must remain readable after PID exit.
    fault_file = None
    try:
        directory = Path(app.debug.journal.directory)
        directory.mkdir(parents=True, exist_ok=True)
        fault_file = (directory / 'native_fault_trace.txt').open(
            'a', encoding='utf-8', newline='\n'
        )
        fault_file.write(
            '\nNativeFaultTrace source='
            + str(metadata['commit'])
            + ' pid='
            + str(__import__('os').getpid())
            + '\n'
        )
        fault_file.flush()
        enable_native_fault_trace(
            metadata.get('emulator_test_only'), True, file=fault_file
        )
        app._nte_native_fault_file = fault_file
        app.debug.journal.emit(
            'native_fault_trace_ready', destination='private_ci_file'
        )
    except Exception as error:
        if fault_file is not None:
            fault_file.close()
        app.debug.journal.exception(error, caught=True)
    from kivy.clock import Clock
    from kivy.core.window import Window
    from .motion_buffer import MotionBuffer

    # This command is unavailable in the delivered ARM64 package. Both the
    # emulator-only build flag and the explicit test launch above are required.
    perf_state = {
        'logging': True,
        'boundaries': [],
        'flip_count': 0,
        'idle_snapshot_nonce': None,
        'input_connection': {},
    }
    app.debug.pause_ci_snapshot_on_scroll = True
    app.debug.ci_snapshots_deferred = 0

    def flip_count(*args):
        perf_state['flip_count'] += 1

    Window.bind(on_flip=flip_count)

    gc_trial = None

    def performance_intent(intent):
        nonlocal gc_trial
        if intent.hasExtra('nte_ci_gc_trial'):
            enabled = bool(intent.getBooleanExtra('nte_ci_gc_trial', True))

            def arm_gc_trial(dt):
                nonlocal gc_trial
                from .ci_gc_barrier import CheckedLoadTrial

                if gc_trial is None:
                    gc_trial = CheckedLoadTrial(app, perf_state)
                gc_trial.arm(enabled)

            Clock.schedule_once(arm_gc_trial, 0)
        if (
            intent.getBooleanExtra('nte_ci_gc_trial_release', False)
            and gc_trial is not None
        ):
            gc_trial.release.set()
        if intent.getBooleanExtra('nte_ci_inventory_gc_check', False):

            def inventory_gc_check(dt):
                try:
                    from .inventory_gc_checks import run_checks

                    assert app.debug.gc_policy.mode == 'BASE'
                    assert app.inventory_menu.store is not None
                    perf_state['inventory_gc_check'] = run_checks(
                        app.user_data_dir,
                        app.vm.catalog,
                        app.inventory_menu.store.records,
                    )
                except Exception as error:
                    import traceback

                    perf_state['inventory_gc_check'] = {
                        'status': 'FAIL',
                        'error': str(error),
                        'stack': traceback.format_exc(),
                    }

            Clock.schedule_once(inventory_gc_check, 0)
        if intent.hasExtra('nte_ci_fill_summary'):
            count = int(intent.getIntExtra('nte_ci_fill_summary', 0))
            if not 0 <= count <= 257:
                raise ValueError('Bounded CI summary fixture only')

            def fill_summary(dt):
                buffer = app.debug.scroll_observer.metrics.variant_summaries
                for _ in range(count):
                    buffer.append(
                        {
                            'status': 'UNVERIFIED_DIAGNOSTIC_FIXTURE',
                            'scroll': 'ci_only_storage_check',
                            'variant_combination': 'CI_ONLY_STORAGE_CHECK',
                        }
                    )
                app.debug.update_buffer_warning()

            Clock.schedule_once(fill_summary, 0)
        if intent.hasExtra('nte_ci_idle_snapshot_nonce'):
            value = str(intent.getStringExtra('nte_ci_idle_snapshot_nonce'))
            Clock.schedule_once(
                lambda dt: perf_state.__setitem__('idle_snapshot_nonce', value), 0
            )
        if intent.hasExtra('nte_ci_load_mode'):
            enabled = bool(intent.getBooleanExtra('nte_ci_load_mode', False))
            Clock.schedule_once(lambda dt: app.set_load_mode(enabled), 0)
        if intent.hasExtra('nte_ci_load_list'):
            kind = str(intent.getStringExtra('nte_ci_load_list'))
            if kind in ('arks', 'inventory'):
                Clock.schedule_once(lambda dt: app.open_load_list(kind), 0)
        if intent.hasExtra('nte_ci_defer_input_flush'):
            enabled = bool(intent.getBooleanExtra('nte_ci_defer_input_flush', False))
            Clock.schedule_once(
                lambda dt, value=enabled: setattr(
                    app.debug, 'defer_input_flush_on_scroll', value
                ),
                0,
            )

        if intent.hasExtra('nte_ci_gc_mode'):
            mode = str(intent.getStringExtra('nte_ci_gc_mode'))
            Clock.schedule_once(
                lambda dt, value=mode: app.debug.gc_policy.request_mode(value), 0
            )

        if intent.hasExtra('nte_ci_pause_snapshot'):
            enabled = bool(intent.getBooleanExtra('nte_ci_pause_snapshot', True))
            Clock.schedule_once(
                lambda dt, value=enabled: setattr(
                    app.debug, 'pause_ci_snapshot_on_scroll', value
                ),
                0,
            )

        if intent.hasExtra('nte_ci_input_connection_program_b64'):
            # install_probe has already required BOTH emulator_test_only and
            # an explicit CI launch. No replay endpoint exists in user ARM APK.
            from android.runnable import run_on_ui_thread

            import base64

            program = base64.b64decode(
                str(intent.getStringExtra('nte_ci_input_connection_program_b64'))
            ).decode('utf-8')
            nonce = str(intent.getStringExtra('nte_ci_input_connection_nonce'))

            @run_on_ui_thread
            def execute():
                try:
                    native = autoclass(
                        'io.github.batlh.nte_gear_optimizer.NteImeConnection'
                    )
                    private = bool(
                        getattr(
                            getattr(app, 'numeric_mirror', None), 'private_input', True
                        )
                    )
                    state = str(native.runProgram(activity.getCurrentFocus(), program))
                    result = {'nonce': nonce, 'native_state': json.loads(state)}
                    Clock.schedule_once(
                        lambda dt: perf_state.__setitem__('input_connection', result), 0
                    )
                    app.debug.journal.emit(
                        'ci_input_connection_result',
                        **input_connection_journal_fields(result, private),
                    )
                except Exception as error:
                    failure = {'nonce': nonce, 'error_type': type(error).__name__}
                    Clock.schedule_once(
                        lambda dt: perf_state.__setitem__('input_connection', failure),
                        0,
                    )
                    app.debug.journal.emit('ci_input_connection_error', **failure)

            execute()

        if intent.hasExtra('nte_ci_locale_hint_probe') and app.numeric_keyboard:
            app.numeric_keyboard.probe_locale_hint()

        if intent.hasExtra('nte_ci_keyboard_scroll_skip'):
            skip = bool(intent.getBooleanExtra('nte_ci_keyboard_scroll_skip', True))
            Clock.schedule_once(
                lambda dt: setattr(
                    app.debug, 'skip_closed_keyboard_poll_on_scroll', skip
                ),
                0,
            )
        if intent.hasExtra('nte_ci_frame_profiling'):
            enabled_profile = bool(
                intent.getBooleanExtra('nte_ci_frame_profiling', True)
            )
            Clock.schedule_once(
                lambda dt: setattr(
                    app.debug.frame_profiler, 'enabled', enabled_profile
                ),
                0,
            )
        if not intent.hasExtra('nte_ci_perf_logging'):
            return
        enabled = bool(intent.getBooleanExtra('nte_ci_perf_logging', True))

        def change(dt):
            journal = app.debug.journal
            before = journal.seq
            journal.enabled = enabled
            perf_state['logging'] = enabled
            perf_state['boundaries'].append({'enabled': enabled, 'seq': before})

        Clock.schedule_once(change, 0)

    from android import activity as android_activity

    android_activity.bind(on_new_intent=performance_intent)
    a3 = activity.getIntent().getBooleanExtra('nte_a3_cause', False)
    trace = None
    if a3:
        from .diagnostic_trace import InputTrace

        trace = InputTrace(
            app,
            lambda row: print(
                'NTE_A3_EVENT=' + json.dumps(row, ensure_ascii=True), flush=True
            ),
        )
        if activity.getIntent().getBooleanExtra('nte_a3_test_exception', False):
            app.debug.test_exception()
        trace.attach_window(Window)
        trace.attach_tree(app.root_box)
        original_render = app.render

        def traced_render(*args, **kwargs):
            original_render(*args, **kwargs)
            trace.attach_tree(app.root_box)

        app.render = traced_render

    def native_surface():
        # Actual Android screen coordinates; never infer native IME panning
        # from the Kivy matrix or the window's visible-frame top.
        java_class = autoclass('java.lang.Class')
        surface_type = java_class.forName('android.view.SurfaceView')
        group_type = java_class.forName('android.view.ViewGroup')

        def find(view):
            if surface_type.isInstance(view):
                return view
            if group_type.isInstance(view):
                group = cast('android.view.ViewGroup', view)
                for i in range(group.getChildCount()):
                    found = find(group.getChildAt(i))
                    if found is not None:
                        return found
            return None

        surface = find(activity.getWindow().getDecorView())
        if surface is None:
            return {'error': 'SurfaceView not found'}
        location = [0, 0]
        surface.getLocationOnScreen(location)
        return {
            'screen_rect': [*location, surface.getWidth(), surface.getHeight()],
            'class': native_class_name(surface),
        }

    motions = MotionBuffer(16)

    def observe_motion(window, kind, touch):
        motions.record(kind, touch)
        return False

    Window.bind(on_motion=observe_motion)

    def rect(widget):
        x, y = widget.to_window(*widget.pos)
        # below_target pans the render matrix without changing logical widget
        # coordinates. Observe the actual matrix; do not reproduce its formula.
        x, y, _ = Window.render_context['modelview_mat'].transform_point(x, y, 0)
        return [
            round(x, 2),
            round(y, 2),
            round(widget.width, 2),
            round(widget.height, 2),
        ]

    sequence = 0

    def snapshot(dt):
        nonlocal sequence
        gesture = app.debug.scroll_observer.metrics.current
        if should_defer_snapshot(app.debug.pause_ci_snapshot_on_scroll, gesture):
            # CI observation must not serialize the full UI tree, read JNI
            # geometry or synchronously ask the writer for seq during scrolling.
            # Resume after inertia; the driver reads a fresh idle snapshot.
            app.debug.ci_snapshots_deferred += 1
            return
        sequence += 1
        frame = autoclass('android.graphics.Rect')()
        activity.getWindow().getDecorView().getWindowVisibleDisplayFrame(frame)
        state = {
            'window': list(Window.size),
            'visual_window': {
                'root_opacity': app.root.opacity,
                'clearcolor': list(Window.clearcolor),
                'native_decor_alpha': activity.getWindow().getDecorView().getAlpha(),
                'native_window_alpha': activity.getWindow().getAttributes().alpha,
                'window_children': [
                    {
                        'type': type(w).__name__,
                        'opacity': w.opacity,
                        'is_open': getattr(w, '_is_open', None),
                    }
                    for w in Window.children
                ],
            },
            'render_origin': list(
                Window.render_context['modelview_mat'].transform_point(0, 0, 0)
            ),
            'rotation': Window.rotation,
            'softinput_mode': Window.softinput_mode,
            'motions': motions.snapshot(),
            'frame': [frame.left, frame.top, frame.right, frame.bottom],
            'header': {name: rect(w) for name, w in app.header_widgets.items()},
            'step': app.vm.step,
            'ark_values_bindings': len(
                app.ark_values_label.get_property_observers('texture_size')
            )
            if getattr(app, 'ark_values_label', None) is not None
            else None,
            'page_labels': [
                {
                    'text': w.text,
                    'opacity': w.opacity,
                    'height': w.height,
                    'texture': list(w.texture_size),
                    'rect': rect(w),
                }
                for w in app.body.walk()
                if hasattr(w, 'texture_size')
                and getattr(w, 'text', '')
                and type(w).__name__ != 'TextInput'
            ],
            'scroll_y': app.scroll.scroll_y,
            'page_scroll': rect(app.scroll),
            'ark_filter': {
                'show_all': getattr(app, 'show_all_arks', False),
                'status': getattr(app, 'ark_filter_status', None),
                'toggle_rect': rect(app.ark_filter_button)
                if getattr(app, 'ark_filter_button', None) is not None
                and app.vm.step == 0
                else None,
            },
            'debug_button': rect(app.debug_button),
            'settings_button': rect(app.settings_button),
            'console': app.inventory_menu.console.snapshot(rect),
            'console_drawn': {
                'footer': app.inventory_menu.console.footer.text,
                'rows': [
                    {
                        'id': identifier,
                        'parts': {k: v.text for k, v in widget.parts.items()},
                    }
                    for identifier, _, widget in app.inventory_menu.console.selector.rendered_rows()
                ],
            }
            if app.inventory_menu.console.popup
            else None,
            'console_data_dir': str(app.user_data_dir),
            'native_touch_cancel': getattr(
                getattr(app, 'native_touch_cancel', None), 'status', 'NOT_INSTALLED'
            ),
            'inventory': {
                'take_button_layout': {
                    key: {
                        'rect': rect(widget),
                        'text': widget.text,
                        'size': list(widget.size),
                        'texture': list(widget.texture_size),
                        'font_size': widget.font_size,
                    }
                    for key, widget in app.inventory_buttons.items()
                }
                if app.vm.step == 2
                else {},
                'metrics': {
                    'density': __import__(
                        'kivy.metrics', fromlist=['Metrics']
                    ).Metrics.density,
                    'fontscale': __import__(
                        'kivy.metrics', fromlist=['Metrics']
                    ).Metrics.fontscale,
                },
                'loaded': app.inventory_menu.store is not None,
                'take_buttons': {k: rect(w) for k, w in app.inventory_buttons.items()}
                if app.vm.step == 2
                else {},
                'loading': app.inventory_menu.loading,
                'load_ms': app.inventory_menu.last_load_ms,
                'selector_warmup': app.inventory_menu.selector_warmup.snapshot(),
                'list_visible_ms': app.inventory_menu.last_list_visible_ms,
                'raster_stats': app.active_selector[2].raster_stats()
                if app.active_selector
                and hasattr(app.active_selector[2], 'raster_stats')
                else {},
                'pool_stats': dict(getattr(app.active_selector[2], 'pool_stats', {}))
                if app.active_selector
                else {},
                'record_count': len(app.inventory_menu.store.records)
                if app.inventory_menu.store
                else 0,
                'records': app.inventory_menu.store.records[:20]
                if app.inventory_menu.store
                else [],
                'archived': sorted(app.inventory_menu.store.archived)
                if app.inventory_menu.store
                else [],
                'form_input': {
                    'rect': rect(app.inventory_menu.form_input),
                    'text': app.inventory_menu.form_input.text,
                    'focus': app.inventory_menu.form_input.focus,
                }
                if app.inventory_menu.form_input is not None
                and app.inventory_menu.form_input.get_root_window() is not None
                else None,
            },
            'persistence': {
                'notice': app.persistence_notice.text,
                'integrity_notice': app.integrity_notice.text,
                'records': [
                    {'id': r['id'], 'name': r['name'], 'modified': r['modified']}
                    for r in app.persistence.store.records
                ],
                'current': app.persistence.store.current,
                'pending': app.persistence.pending is not None,
                'writes_in_flight': sum(not f.done() for f in app.persistence.futures),
                'name_input': {
                    'rect': rect(app.settings_menu.name_input),
                    'text': app.settings_menu.name_input.text,
                    'focus': app.settings_menu.name_input.focus,
                }
                if app.settings_menu.name_input is not None
                and app.settings_menu.name_input.parent is not None
                else None,
            },
            'screen_awake': app.debug.screen_awake.snapshot(),
            'result_texture_warmup': app.result_warmup.snapshot(),
            'character_id': app.vm.character_id,
            'ark_id': app.vm.ark_id,
            'profile_id': app.vm.profile_id,
            'branch_id': app.vm.branch_id,
            'profile': app.vm.profile(),
            'selectors': {
                label: {
                    'rect': rect(w),
                    'choices': app.selector_specs[label][0],
                    'selected': app.selector_specs[label][1],
                }
                for label, w in app.selector_widgets.items()
            },
            'inputs': {
                group + ':' + field: {
                    'rect': rect(w),
                    'text': w.text,
                    'focus': w.focus,
                    'hint': w._nte_hint.text,
                    'cursor_index': w.cursor_index(),
                    'selection_text': w.selection_text,
                }
                for (group, field), w in app.inputs.items()
            },
            'decimal_buttons': {
                ':'.join(k): rect(w) for k, w in app.decimal_buttons.items()
            },
            'load_inputs': {
                ':'.join(map(str, k)): {
                    'rect': rect(w),
                    'text': w.text,
                    'focus': w.focus,
                    'hint': w._nte_hint.text,
                }
                for k, w in app.load_fields.items()
            }
            if app.load_mode.enabled and app.vm.step == 2
            else {},
            'load_decimal_buttons': {
                ':'.join(map(str, k)): rect(w) for k, w in app.load_commas.items()
            }
            if app.load_mode.enabled and app.vm.step == 2
            else {},
            'comparison_inputs': {
                'current': dict(app.vm.current),
                'before': dict(app.vm.item_x),
                'after': dict(app.vm.item_y),
                'white': app.vm.white_panel_base,
            },
            'load_mode': {
                'available': app.load_mode.available,
                'enabled': app.load_mode.enabled,
                'choice': app.load_mode.choice,
                'fields': len(app.load_fields),
            },
            'input_connection': dict(perf_state['input_connection']),
            'numeric_locale_probe': dict(
                getattr(app.numeric_keyboard, 'locale_probe_state', {})
            ),
            'numeric_flags': getattr(
                getattr(app, 'numeric_keyboard', None), 'last', None
            ),
            'next': rect(app.next_button),
            'back': rect(app.back_button),
        }
        if a3:
            summary = app.debug.scroll_observer.summary()
            state['performance_probe'] = {
                **perf_state,
                'scroll_active': app.debug.scroll_observer.metrics.current is not None,
                'active_contacts': len(app.active_touches),
                'display': summary['display'],
                'profiling_enabled': app.debug.frame_profiler.enabled,
                'gc_policy': app.debug.gc_policy.snapshot(),
                'input_flush_skips': app.debug.input_flush_skips,
                'defer_input_flush': app.debug.defer_input_flush_on_scroll,
                'keyboard_probe_skips': app.debug.keyboard_probe_skips,
                'ci_snapshots_deferred': app.debug.ci_snapshots_deferred,
                'ci_snapshot_pause': app.debug.pause_ci_snapshot_on_scroll,
                'keyboard_scroll_skip': app.debug.skip_closed_keyboard_poll_on_scroll,
                'refresh_reads': summary['refresh_reads'],
                'refresh_reads_during_gesture': summary['refresh_reads_during_gesture'],
                'display_listener_status': summary['display_listener_status'],
                'physics': summary['physics'],
                'gestures': [
                    {
                        **g,
                        'frame_profile': {
                            k: (
                                {
                                    kk: vv
                                    for kk, vv in v.items()
                                    if kk != 'frames'
                                    or app.debug.scroll_observer.metrics.current is None
                                }
                                if k == 'attribution'
                                else v
                            )
                            for k, v in g.get('frame_profile', {}).items()
                            if k != 'rows'
                            or app.debug.scroll_observer.metrics.current is None
                        },
                    }
                    for g in summary['gestures'][-8:]
                ],
                'journal_seq': app.debug.journal.seq,
                'body_padding': list(app.body.padding),
                'page_id': id(app.body),
                'touch_target': app.debug.last_consumer,
                'touch_chain': app.debug.last_chain,
                'touch_slop_policy': app.debug.touch_intent.policy,
                'touch_intents': app.debug.touch_intent.recent,
                'input_ids': {':'.join(k): id(w) for k, w in app.inputs.items()},
                'viewport_native_read_counters': {
                    key: getattr(app.keyboard_viewport, key, None)
                    for key in [
                        'native_reads',
                        'native_reads_while_touch',
                        'deferred_native_reads',
                    ]
                },
                'viewport_measurement': getattr(
                    app.keyboard_viewport, 'last_measurement', None
                )
                if hasattr(app, 'keyboard_viewport')
                else None,
            }
            variants = getattr(app.debug, 'variants', None)
            state['render_variants'] = (
                variants.snapshot() if variants is not None else None
            )
            state['variant_idle_measurement'] = (
                variants.idle_measurement if variants is not None else None
            )
            state['variant_groups'] = summary.get('by_variant_view', [])
            state['gesture_start_profiles'] = (
                app.debug.frame_profiler.start_profile_snapshot()
            )
            state['report_buffer_warning'] = (
                app.debug.scroll_observer.metrics.variant_summaries.warning()
            )
            debug_scroll = getattr(app, 'active_debug_scroll', None)
            state['debug_scroll'] = (
                rect(debug_scroll) if debug_scroll is not None else None
            )
            state['debug_button'] = rect(app.debug_button)
            state['zeros'] = [rect(widget) for widget in app.zero_buttons]
            state['jumps'] = {
                str(step): rect(widget) for step, widget in app.jump_buttons.items()
            }
            state['result'] = app.vm.last_result
            state['input_hints'] = {
                ':'.join(key): widget.text for key, widget in app.input_hints.items()
            }
            if app.active_debug:
                popup, buttons = app.active_debug
                state['debug'] = {
                    'bounds': rect(popup),
                    'buttons': {label: rect(w) for label, w in buttons.items()},
                    'button_text_layout': {
                        label: {
                            'size': list(w.size),
                            'texture': list(w.texture_size),
                            'text_size': list(w.text_size),
                            'shorten': w.shorten,
                        }
                        for label, w in buttons.items()
                    },
                    'warning_rect': rect(app.debug.warning_panel[2])
                    if app.debug.warning_panel
                    and app.debug.warning_panel[2] is not None
                    else None,
                }
            try:
                state['native_surface'] = native_surface()
                state['input_visibility'] = {
                    group + ':' + field: trace.describe(widget)
                    for (group, field), widget in app.inputs.items()
                }
                frame_values = [frame.left, frame.top, frame.right, frame.bottom]
                if getattr(app, '_a3_last_frame', None) != frame_values:
                    trace.emit(
                        'native_visible_frame',
                        frame=frame_values,
                        surface=state['native_surface'],
                    )
                    app._a3_last_frame = frame_values
            except Exception as error:
                state['native_surface'] = {'error': type(error).__name__}

        control = getattr(app.settings_menu, 'import_control', None)
        state['import_progress'] = control.snapshot() if control is not None else None
        if app.active_selector:
            title, popup, scroll, cancel = app.active_selector
            state['modal'] = {
                'title': title,
                'bounds': rect(popup),
                'scroll': rect(scroll),
                'scroll_y': scroll.scroll_y,
                'scroll_timeout': scroll.scroll_timeout,
                'scroll_distance': scroll.scroll_distance,
                'touch_active': scroll._touch is not None,
                'cancel': rect(cancel),
                **selector_probe_view(
                    len(scroll.entries),
                    lambda: app.selector_probe_rows(rect),
                    app.selector_rows,
                    rect,
                ),
            }
        for line in encode_probe(state, sequence):
            print(line, flush=True)

    Clock.schedule_interval(snapshot, 0.4)
