---
title: Replacing Squirrel Foundation with statemachine-core in telecom services
date: 2024-08-08
summary: Comparing the stagnant squirrel-foundation FSM library against micronaut-sip's zero-reflection, SCXML-backed statemachine-core engine for modern Java and GraalVM Native telecom workloads.
tags: telecom, statemachine, scxml, micronaut, graalvm
---

For over a decade, [squirrel-foundation](https://github.com/hekailiang/squirrel) (`org.squirrelframework:squirrel-foundation`) has been one of the quiet workhorses of Java telecommunications systems. Call-control engines, SIP B2BUAs, IVR session managers, and billing workflows adopted it because it offered a lighter, more programmatic alternative to sprawling `switch` blocks or heavy Spring-coupled state machines.

The problem is that Squirrel's development has been effectively stagnant for years. Created in 2013, its active feature cycle wrapped up around version `0.3.8` in April 2015. Aside from sporadic bug fixes and dependency bumps up to `0.3.10` in August 2022, it never reached `1.0` and has seen no new architectural features since its early Java 7/8 era. Its Maven build still targets Java 8, passes `-XX:MaxPermSize=128m` to Surefire, and pulls in Guava, MVEL 2.1.8, Commons Lang 3.1, and SLF4J 1.7.

As part of [micronaut-sip](https://github.com/net-pilgrim/micronaut-sip), we built [statemachine-core](https://github.com/net-pilgrim/micronaut-sip/tree/master/statemachine-core) as a modern, zero-reflection replacement designed for high-density telecom signaling, W3C SCXML/CCXML/VoiceXML compliance, Java Virtual Threads, and GraalVM Native Image builds.

## Architecture at a glance

Rather than bolting annotations, XML import, and fluent builders onto a reflection-driven class hierarchy, `statemachine-core` compiles all three authoring styles into a single immutable `StateMachineDefinition` blueprint shared safely across thousands of concurrent sessions:

```mermaid
flowchart LR
    XML["SCXML / XML Document"] --> DEF
    FLUENT["TypedStateMachineBuilder"] --> DEF
    AOT["@StateMachine Bean (Micronaut AOT)"] --> DEF

    DEF["Immutable StateMachineDefinition"]
    DEF --> S1["StateMachineSession #1"]
    DEF --> S2["StateMachineSession #N"]

    S1 --> RT["FIFO Queue + processLock + Virtual-Thread Timers"]
```

## Side-by-side comparison

| Dimension | `squirrel-foundation` (`0.3.10`) | `statemachine-core` (`micronaut-sip`) |
| :--- | :--- | :--- |
| **Development status** | Created 2013; feature work stalled after 2015 (`0.3.8`), last patch `0.3.10` (Aug 2022), never reached `1.0` | Actively maintained inside `micronaut-sip` for modern Java runtimes |
| **Footprint & dependencies** | 152 Java source files; Guava 29, MVEL 2.1.8, Commons Lang 3.1, SLF4J 1.7 | 37 Java source files; `micronaut-core` and `slf4j-api` only |
| **Reflection & GraalVM Native** | Heavy runtime reflection (17 source files import `java.lang.reflect`; `SquirrelProvider`, `ReflectUtils.invoke`, MVEL) | Zero `java.lang.reflect` usage; Micronaut AOT `@Executable` and `@Introspected` (`BeanIntrospector`) |
| **Authoring styles** | Fluent builder, annotations with string method names, convention-over-configuration method naming, non-standard XML import/export | Three unified front-ends: W3C SCXML 1.0 / XML, Typed Fluent Java Builder, and Micronaut AOT `@StateMachine` annotations |
| **Validation** | String method, state, and event names checked at runtime; typos surface only when building or firing | Fail-fast blueprint checks plus opt-in compile-time `javac` validation via `StateMachineTypeElementVisitor` |
| **Guards & expressions** | Anonymous `Condition` classes or MVEL strings (`"Name:::expr"`) | Composable Java `Predicate` / `BiPredicate` lambdas, `@Guard` beans, and a zero-dependency ECMAScript-style `ExpressionEvaluator` |
| **Timers & concurrency** | Platform `ExecutorService` / `ScheduledExecutorService` via global `SquirrelConfiguration`; `TimedStateImpl` stores instance futures inside state definitions | Per-session `scheduledTasks` map (`schedule` / `cancelTimer`, SCXML `<send delay>` / `<cancel>`) dispatching onto Java Virtual Threads |
| **SCXML / telecom standards** | Custom SCXML-like dialect explicitly documented as non-standard | Standard W3C SCXML 1.0 microstep semantics (`onExit` → actions → `onEntry` → final-state check → eventless transitions) powering CCXML and VoiceXML 3.0 |
| **UML statechart extras** | Built-in hierarchical states, parallel regions, shallow/deep history, linked sub-machines, DOT export | Flat state model with targetless, eventless, and wildcard (`*` / `foo.*`) transitions for predictable, low-overhead sessions |
| **License** | Apache-2.0 | AGPL-3.0 (dual commercial licensing available) |

## Five engineering differences that matter in production

### 1. Zero runtime reflection vs. reflection everywhere

Squirrel predates AOT Java frameworks. Internally, `SquirrelProvider` resolves interfaces to `*Impl` classes by string naming conventions, `AbstractStateMachine` scans methods by naming patterns (`transitFromAToBOnGoToB`, `entryB`, `exitA`), `MethodCallActionImpl` invokes actions via `ReflectUtils.invoke`, and MVEL evaluates dynamic expressions at runtime. Across the codebase, 17 classes directly depend on `java.lang.reflect`.

That model works on a classic JIT JVM, but it fights **GraalVM Native Image** at every turn — forcing brittle `reflect-config.json` maintenance every time a transition method is added or renamed.

`statemachine-core` has **zero** `java.lang.reflect` imports. Annotated handlers use Micronaut's compile-time `ExecutableMethod` metadata, and expression property lookups (`ctx.vip`) resolve through Micronaut `@Introspected` (`BeanIntrospector`). Native binaries compile cleanly with no manual reflection hints.

### 2. Compile-time validation vs. runtime surprises

In Squirrel, wiring methods by string (`callMethod("fromAToB")`, `@Transit(from = "A", to = "B", on = "ToB", callMethod = "...")`) or by magic method names means a single typo in a state name, event name, or handler signature only fails at runtime — sometimes only when a rare telecom failure branch executes in production.

`statemachine-core` catches mistakes earlier in two ways:

- **Typed Fluent Builder:** States and events are Java `enum` constants, guards are composed `Predicate` / `BiPredicate` lambdas, and actions are `Consumer` / `BiConsumer` references checked directly by `javac`.
- **Micronaut AOT Annotations:** Adding `statemachine-core` as an `annotationProcessor` activates `StateMachineTypeElementVisitor`, which fails compilation immediately if `initial`, `finals`, `from`, `to`, `on`, `@OnEntry`, `@OnExit`, or `@Guard` references a nonexistent enum constant or guard method.

### 3. Eliminating MVEL and legacy transitive weight

In telecom environments with strict security auditing, carrying `mvel2:2.1.8.Final`, `guava:29.0-jre`, and `commons-lang3:3.1` just to run finite state machines is unnecessary exposure.

`statemachine-core` replaces MVEL with a compact, zero-dependency recursive-descent `ExpressionEvaluator` supporting ECMAScript-style operators, `In('stateId')`, lists, maps, W3C DOM traversal, and `@Introspected` beans. When you do not need string expressions at all, typed Java guards and `@Guard` methods avoid dynamic evaluation completely.

### 4. Session-scoped Virtual Thread timers vs. shared mutable state

Telecom signaling depends heavily on timers — ring timeouts, RFC 3261 retransmission timers, session-refresh deadlines, and media server watchdogs.

In Squirrel, `SquirrelConfiguration` defaults to a single-threaded fixed `ExecutorService`, and `TimedStateImpl` tracks active `Future<?>` handles inside a map stored on the shared state definition itself (even carrying a source comment noting it is not a good place for runtime data).

In `statemachine-core`, timers are first-class per-session operations (`<send event="..." delay="..." sendid="..."/>` / `<cancel sendid="..."/>` in XML, or `fsm.schedule(...)` / `fsm.cancelTimer(...)` in Java). A lightweight daemon scheduler dispatches expired timers onto **Java Virtual Threads**, `StateMachineSession.processEvent` serializes concurrent callers and timer callbacks through an internal FIFO queue and `processLock`, and `terminate()` cancels every pending timer automatically.

### 5. Real SCXML 1.0 semantics for voice and call control

Squirrel's README explicitly notes that its `UntypedStateMachineImporter` dialect is "not equal to standard SCXML." That is fine for generic CRUD workflows, but telecom standards like **W3C CCXML** and **VoiceXML 3.0** are built directly around SCXML event-loop and microstep rules.

`statemachine-core` implements SCXML 1.0 microsteps natively — `onExit(source)` → transition actions → `onEntry(target)` → final-state termination check → automatic eventless transitions (capped at 64 hops) — and lets higher-level modules register custom XML action tags. Inside `micronaut-sip`, the exact same engine drives both `micronaut-ccxml` and `micronaut-vxml`.

## Code comparison: a call-setup state machine

Consider a simple telecom call lifecycle: a call moves from `IDLE` to `RINGING`, starts a ring timeout, transitions to `CONNECTED` on `ANSWER` (with a guard checking authorization), or terminates in `ENDED` on timeout or hangup.

### With `squirrel-foundation`

Handlers require subclassing `AbstractStateMachine` (or `AbstractUntypedStateMachine`), repeating four generic type parameters or annotation metadata, and matching fixed 4-argument signatures wired by string method names:

```java
@StateMachineParameters(
        stateType = CallState.class,
        eventType = CallEvent.class,
        contextType = CallCtx.class
)
class CallSquirrelFsm extends AbstractUntypedStateMachine {

    protected void onAnswer(CallState from, CallState to, CallEvent event, CallCtx ctx) {
        ctx.answered = true;
    }

    protected void onEnded(CallState from, CallState to, CallEvent event, CallCtx ctx) {
        ctx.releaseMedia();
    }
}

UntypedStateMachineBuilder builder = StateMachineBuilderFactory.create(CallSquirrelFsm.class);
builder.externalTransition()
        .from(CallState.IDLE).to(CallState.RINGING).on(CallEvent.INVITE);
builder.externalTransition()
        .from(CallState.RINGING).to(CallState.CONNECTED).on(CallEvent.ANSWER)
        .when(new AnonymousCondition<CallCtx>() {
            @Override
            public boolean isSatisfied(CallCtx ctx) {
                return ctx != null && ctx.authorized;
            }
        })
        .callMethod("onAnswer");
builder.externalTransition()
        .from(CallState.RINGING).to(CallState.ENDED).on(CallEvent.RING_TIMEOUT);
builder.onEntry(CallState.ENDED).callMethod("onEnded");

UntypedStateMachine fsm = builder.newStateMachine(CallState.IDLE);
fsm.fire(CallEvent.INVITE, ctx);
```

### With `statemachine-core` (Micronaut AOT annotations)

No base class is required, handler parameters are injected flexibly in any subset or order (`CallCtx`, `TypedEvent<E>`, `E`, `S`, `StateMachineSession`), guards are type-safe boolean methods, and typos fail at compile time:

```java
@StateMachine(
        id = "call_flow",
        states = CallState.class,
        events = CallEvent.class,
        initial = "IDLE",
        finals = {"ENDED"}
)
public class CallWorkflow {

    @Guard
    boolean isAuthorized(CallCtx ctx) {
        return ctx.authorized;
    }

    @OnTransition(from = "IDLE", on = "INVITE", to = "RINGING")
    void startRinging(StateMachineSession session) {
        session.send("'RING_TIMEOUT'", null, null, "'ringTimer'", "30s", null, null);
    }

    @OnTransition(from = "RINGING", on = "ANSWER", to = "CONNECTED", guard = "isAuthorized")
    void answer(CallCtx ctx, StateMachineSession session) {
        session.cancelScheduledEvent("'ringTimer'");
        ctx.answered = true;
    }

    @OnTransition(from = {"RINGING", "CONNECTED"}, on = {"RING_TIMEOUT", "BYE"}, to = "ENDED")
    void hangup() { }

    @OnEntry("ENDED")
    void onEnded(CallCtx ctx) {
        ctx.releaseMedia();
    }
}
```

Creating and driving isolated sessions from the injected `AnnotatedStateMachineFactory` reuses one cached immutable definition:

```java
TypedStateMachine<CallState, CallEvent, CallCtx> fsm =
        factory.create(CallWorkflow.class, callId, new CallCtx(true));
fsm.fire(CallEvent.INVITE);
fsm.fire(CallEvent.ANSWER);
fsm.fire(CallEvent.BYE); // enters ENDED (final) -> cancels timers, fsm.isTerminated() == true
```

If you prefer keeping transitions purely programmatic — without annotations or Micronaut DI — the **Typed Fluent Builder** (`TypedStateMachineDefinition.builder(...)`) exposes the exact same runtime with lambda guards and `fsm.schedule(CallEvent.RING_TIMEOUT, Duration.ofSeconds(30), "ringTimer")`. And when call flows must be hot-loaded or authored by telecom specialists, the same engine executes standard `<scxml>` documents directly.

## Honest trade-offs: when Squirrel still has a niche

Engineering decisions should be explicit about what you give up, not just what you gain:

- **Hierarchical & parallel UML statecharts:** `squirrel-foundation` includes nested composite states, orthogonal parallel regions, shallow/deep history pseudo-states, linked sub-machines, and GraphViz DOT export. `statemachine-core` intentionally keeps a flat state model so session execution stays simple, predictable, and easy to audit in 37 classes. If your domain relies heavily on deep orthogonal parallel regions, you either model them as cooperating sessions or keep a full UML statechart engine.
- **Licensing:** Squirrel is Apache-2.0. `statemachine-core` is published under AGPL-3.0 as part of `micronaut-sip`, with commercial dual-licensing available through `net-pilgrim` for organizations that cannot adopt AGPL.

## Migrating off Squirrel

For most telecom services migrating from `squirrel-foundation` to `statemachine-core`, the transition is mechanical:

1. **Map states and events to Java `enum` types** (replacing raw `String` states or custom `Converter` registrations).
2. **Replace `AbstractStateMachine` subclasses** with either a `@StateMachine` Micronaut bean or a shared `TypedStateMachineDefinition` built via `TypedStateMachineBuilder`.
3. **Convert `Condition` / `whenMvel(...)` expressions** into `@Guard` methods, composed `.when(...)` lambdas, or `@Introspected` `.whenExpr(...)` predicates — and drop MVEL and Guava from your dependency tree.
4. **Move `TimedState` timers** to per-session `schedule(...)` / `cancelTimer(...)` calls (or SCXML `<send delay>` / `<cancel>`), letting `terminate()` handle cleanup automatically.
5. **Enable compile-time validation** in Gradle so refactoring state or event names never leaves silent runtime breakage:

```groovy
dependencies {
    implementation("net.pilgrim:statemachine-core:<version>")
    annotationProcessor("net.pilgrim:statemachine-core:<version>")
}
```

> Telecom infrastructure lasts for decades; the libraries underneath it should not be frozen in 2015. Moving to a zero-reflection, SCXML-compliant engine gives teams compile-time safety, Virtual Thread scalability, and clean GraalVM Native images without carrying a legacy dependency stack.
