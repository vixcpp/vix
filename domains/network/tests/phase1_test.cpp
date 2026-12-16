#include "Engine.hpp"
#include "CoroutineTask.hpp"
#include <vix/network/Address.hpp>
#include <vix/network/Operation.hpp>
#include <vix/network/Provider.hpp>
#include <vix/network/TcpConnection.hpp>
#include <sys/socket.h>
#include <sys/wait.h>
#include <netinet/in.h>
#include <fcntl.h>
#include <unistd.h>
#include <cassert>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <memory>
#include <thread>
#include <vector>
#include <type_traits>
#include <utility>
#include <exception>
using namespace vix::network::detail;
static NativeSocket native_socket_from_valid_descriptor(int descriptor)
{
  if(descriptor<0)std::abort();
  return static_cast<NativeSocket>(descriptor);
}
static bool wait_for(const std::atomic<int>&v,int n){for(int i=0;i<100;i++){if(v.load()>=n)return true;std::this_thread::sleep_for(std::chrono::milliseconds(10));}return false;}
template<class T> struct AwaitObservation { std::mutex mutex;std::optional<vix::Completion<T>> completion;std::atomic<bool>finished{},released_before_resume{};std::atomic<unsigned>resumes{}; };
template<class T> struct AwaitHarness { struct promise_type { std::shared_ptr<vix::network::test_detail::FinalSuspendState> final_suspend_state=std::make_shared<vix::network::test_detail::FinalSuspendState>();AwaitHarness get_return_object(){return AwaitHarness{std::coroutine_handle<promise_type>::from_promise(*this)};}std::suspend_never initial_suspend() noexcept{return{};}vix::network::test_detail::FinalSuspendAwaiter<promise_type> final_suspend() noexcept{return{};}void return_void() noexcept{}void unhandled_exception() noexcept{std::terminate();} };std::coroutine_handle<promise_type> handle{};explicit AwaitHarness(std::coroutine_handle<promise_type> value):handle(value){}AwaitHarness(AwaitHarness&&other)noexcept:handle(std::exchange(other.handle,{})){}AwaitHarness(const AwaitHarness&)=delete;~AwaitHarness(){vix::network::test_detail::destroy_after_final_suspend(handle);}void abandon_while_continuation_held_for_test() noexcept{if(!handle)std::terminate();auto owned=std::exchange(handle,{});owned.destroy();} };
template<class T> AwaitHarness<T> await_operation(Operation<T> operation,std::shared_ptr<AwaitObservation<T>> observation,std::shared_ptr<ProviderCore> provider){auto completion=co_await std::move(operation);observation->released_before_resume=provider->active_operations_for_test()==0;{std::lock_guard lock(observation->mutex);observation->completion.emplace(std::move(completion));}++observation->resumes;observation->finished=true;}
template<class T> AwaitHarness<T> await_candidate_operation(vix::network::Operation<T> operation,std::shared_ptr<AwaitObservation<T>> observation){auto completion=co_await std::move(operation);{std::lock_guard lock(observation->mutex);observation->completion.emplace(std::move(completion));}++observation->resumes;observation->finished=true;}
int main(){
  using vix::network::Address;using vix::network::AddressFamily;using vix::network::Endpoint;
  auto ipv4=Address::parse("127.0.0.1");assert(ipv4&&ipv4.value().family()==AddressFamily::ipv4&&ipv4.value().display()=="127.0.0.1");
  auto ipv6=Address::parse("2001:0db8:0:0:0:0:0:1");auto ipv6_short=Address::parse("2001:db8::1");assert(ipv6&&ipv6_short&&ipv6.value()==ipv6_short.value()&&ipv6.value().display()=="2001:db8::1");
  auto scoped=Address::parse("fe80::1%3");assert(scoped&&scoped.value().scope_id()==3&&Address::parse(scoped.value().display()).value()==scoped.value());
  assert(!Address::parse("example.com")&&!Address::parse("127.0.0")&&!Address::parse("fe80::1%eth0"));
  auto endpoint=Endpoint::create(ipv4.value(),65535);assert(endpoint&&endpoint.value().port()==65535);assert(Endpoint::create(ipv4.value(),0));assert(!Endpoint::create(ipv4.value(),65536));
  static_assert(!std::is_copy_constructible_v<vix::network::Provider>&&std::is_move_constructible_v<vix::network::Provider>);
  static_assert(!std::is_copy_constructible_v<vix::network::TcpConnection>&&std::is_move_constructible_v<vix::network::TcpConnection>);
  static_assert(!std::is_copy_constructible_v<vix::network::Operation<int>>&&std::is_move_constructible_v<vix::network::Operation<int>>);
  using CandidateAwait=vix::network::Operation<int>::Awaiter (vix::network::Operation<int>::*)() &&;
  static_assert(!std::is_invocable_v<CandidateAwait,vix::network::Operation<int>&>);
  static_assert(std::is_invocable_v<CandidateAwait,vix::network::Operation<int>&&>);
  static_assert(std::is_default_constructible_v<vix::network::OperationOptions>);
  // `completed_scheduled` is published before the ordered cleanup tail.  The
  // trace is the test-visible completion boundary for suspended records.
  // The reactor and continuation workers can be delayed by parallel Release
  // qualification. Keep the terminal-state assertion, with the same bounded
  // scheduling allowance used by the reactor fence below.
  auto wait_terminal=[](const auto& record){
    const auto until=std::chrono::steady_clock::now()+std::chrono::seconds(5);
    while(std::chrono::steady_clock::now()<until){
      if(record->terminal_trace_for_test().size()==8)return true;
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    return record->terminal_trace_for_test().size()==8;
  };
  // These contract probes run before this process has created worker threads.
  // They isolate the required Provider-destruction Fault policy from the test process.
  auto provider_death_probe=[](bool resource){auto child=fork();assert(child>=0);if(child==0){std::set_terminate([]{std::_Exit(42);});auto made=ProviderCore::create();if(!made)std::_Exit(43);auto provider=made.take();if(resource)provider->add_resource();else provider->add_operation();provider.reset();std::_Exit(44);}int status{};assert(waitpid(child,&status,0)==child);assert(WIFEXITED(status)&&WEXITSTATUS(status)==42);};
  provider_death_probe(false);provider_death_probe(true);
  // A queued callback can own the final provider reference. Its destruction
  // runs on the reactor and must retire the provider from another thread.
  {
    const auto child = fork();
    assert(child >= 0);
    if (child == 0)
    {
      std::set_terminate([] { std::_Exit(45); });
      auto made = ProviderCore::create();
      if (!made) std::_Exit(46);
      auto provider = made.take();
      std::atomic<bool> entered{false}, proceed{false}, released{false};
      if (!provider->post([hold = provider, &entered, &proceed, &released]() mutable {
        entered = true;
        while (!proceed.load()) std::this_thread::yield();
        hold.reset();
        released = true;
      })) std::_Exit(47);
      const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(2);
      while (!entered.load() && std::chrono::steady_clock::now() < until)
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
      if (!entered.load()) std::_Exit(48);
      provider.reset();
      proceed = true;
      while (!released.load() && std::chrono::steady_clock::now() < until)
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
      if (!released.load()) std::_Exit(49);
      std::this_thread::sleep_for(std::chrono::milliseconds(50));
      std::_Exit(0);
    }
    int status{};
    assert(waitpid(child, &status, 0) == child);
    assert(WIFEXITED(status) && WEXITSTATUS(status) == 0);
  }
  // Candidate public Provider and TcpConnection remain internal-only until
  // connect exists; CandidateAccess is deliberately a detail test hook.
  auto candidate_created=vix::network::Provider::create();assert(candidate_created);auto candidate_provider=candidate_created.take();auto moved_provider=std::move(candidate_provider);auto moved_from_shutdown=candidate_provider.shutdown();assert(!moved_from_shutdown&&moved_from_shutdown.error().identity()==vix::network::provider_stopped);auto candidate_core=CandidateAccess::core_for_test(moved_provider);assert(candidate_core->active_resources_for_test()==0);
  int candidate_pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,candidate_pair)==0);auto candidate_connection=CandidateAccess::adopt_tcp_for_test(moved_provider,candidate_pair[0]);assert(CandidateAccess::native_fd_for_test(candidate_connection)==candidate_pair[0]&&candidate_core->active_resources_for_test()==1);auto moved_connection=std::move(candidate_connection);assert(CandidateAccess::native_fd_for_test(candidate_connection)==-1&&CandidateAccess::native_fd_for_test(moved_connection)==candidate_pair[0]);assert(!moved_provider.shutdown());assert(moved_connection.close());assert(CandidateAccess::native_fd_for_test(moved_connection)==-1&&fcntl(candidate_pair[0],F_GETFD)==-1&&errno==EBADF&&candidate_core->active_resources_for_test()==0);assert(moved_connection.close());assert(moved_provider.shutdown());close(candidate_pair[1]);
  auto fallback_created=vix::network::Provider::create();assert(fallback_created);auto fallback_provider=fallback_created.take();auto fallback_core=CandidateAccess::core_for_test(fallback_provider);int fallback_pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,fallback_pair)==0);{auto fallback_connection=CandidateAccess::adopt_tcp_for_test(fallback_provider,fallback_pair[0]);assert(fallback_core->active_resources_for_test()==1);}assert(fcntl(fallback_pair[0],F_GETFD)==-1&&errno==EBADF&&fallback_core->active_resources_for_test()==0);assert(fallback_provider.shutdown());close(fallback_pair[1]);
  auto public_core_created=vix::network::Provider::create();assert(public_core_created);auto public_provider=public_core_created.take();auto public_core=CandidateAccess::core_for_test(public_provider);
  auto candidate_int=OperationFactory<int>::make(public_core,[](auto record){record->complete(vix::Completion<int>{31});});auto candidate_int_observation=std::make_shared<AwaitObservation<int>>();auto candidate_int_task=await_candidate_operation(std::move(candidate_int),candidate_int_observation);assert(candidate_int_observation->finished);{std::lock_guard lock(candidate_int_observation->mutex);assert(candidate_int_observation->completion->take()==31);}
  auto candidate_void=OperationFactory<void>::make(public_core,[](auto record){record->publish_native_for_test(vix::Completion<void>::success());});auto candidate_void_observation=std::make_shared<AwaitObservation<void>>();auto candidate_void_task=await_candidate_operation(std::move(candidate_void),candidate_void_observation);for(int i=0;i<200&&!candidate_void_observation->finished;i++)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(candidate_void_observation->finished);{std::lock_guard lock(candidate_void_observation->mutex);assert(candidate_void_observation->completion->status()==vix::CompletionStatus::Success);}
  auto candidate_move=OperationFactory<std::unique_ptr<int>>::make(public_core,[](auto record){record->complete(vix::Completion<std::unique_ptr<int>>{std::make_unique<int>(37)});});auto candidate_move_observation=std::make_shared<AwaitObservation<std::unique_ptr<int>>>();auto candidate_move_task=await_candidate_operation(std::move(candidate_move),candidate_move_observation);assert(candidate_move_observation->finished);{std::lock_guard lock(candidate_move_observation->mutex);assert(*candidate_move_observation->completion->take()==37);}assert(public_provider.shutdown());
  auto candidate_provider_death_probe=[](){auto child=fork();assert(child>=0);if(child==0){std::set_terminate([]{std::_Exit(42);});std::optional<vix::network::TcpConnection> connection;{auto made=vix::network::Provider::create();if(!made)std::_Exit(43);auto provider=made.take();int pair[2];if(socketpair(AF_UNIX,SOCK_STREAM,0,pair)!=0)std::_Exit(44);connection.emplace(CandidateAccess::adopt_tcp_for_test(provider,pair[0]));close(pair[1]);}std::_Exit(45);}int status{};assert(waitpid(child,&status,0)==child);assert(WIFEXITED(status)&&WEXITSTATUS(status)==42);};candidate_provider_death_probe();
  // Phase 2A: real numeric IPv4 TCP connect.  The listener is plain POSIX;
  // only the client uses the candidate public Network API.
  int listener=::socket(AF_INET,SOCK_STREAM,0);if(listener>=0){sockaddr_in loopback{};loopback.sin_family=AF_INET;loopback.sin_addr.s_addr=htonl(INADDR_LOOPBACK);assert(::bind(listener,reinterpret_cast<sockaddr*>(&loopback),sizeof loopback)==0);assert(::listen(listener,1)==0);socklen_t loopback_size=sizeof loopback;assert(::getsockname(listener,reinterpret_cast<sockaddr*>(&loopback),&loopback_size)==0);auto loopback_address=Address::parse("127.0.0.1");assert(loopback_address);auto loopback_endpoint=Endpoint::create(loopback_address.take(),ntohs(loopback.sin_port));assert(loopback_endpoint);
  auto connect_created=vix::network::Provider::create();assert(connect_created);auto connect_provider=connect_created.take();auto connect_core=CandidateAccess::core_for_test(connect_provider);auto connect_observation=std::make_shared<AwaitObservation<vix::network::TcpConnection>>();auto connect_task=await_candidate_operation(connect_provider.connect(loopback_endpoint.take()),connect_observation);for(int i=0;i<200&&!connect_observation->finished;i++)std::this_thread::sleep_for(std::chrono::milliseconds(1));assert(connect_observation->finished);int accepted=accept4(listener,nullptr,nullptr,SOCK_CLOEXEC);assert(accepted>=0);{std::lock_guard lock(connect_observation->mutex);assert(connect_observation->completion->status()==vix::CompletionStatus::Success);auto connection=connect_observation->completion->take();assert(connect_core->active_operations_for_test()==0&&connect_core->active_resources_for_test()==1);assert(!connect_provider.shutdown());assert(connection.close());assert(connect_core->active_resources_for_test()==0);}close(accepted);close(listener);assert(connect_provider.shutdown());}
  // Destination port zero is a valid Endpoint value but never reaches socket/connect.
  auto zero_address=Address::parse("127.0.0.1");assert(zero_address);auto zero_endpoint=Endpoint::create(zero_address.take(),0);assert(zero_endpoint);auto zero_created=vix::network::Provider::create();assert(zero_created);auto zero_provider=zero_created.take();auto zero_observation=std::make_shared<AwaitObservation<vix::network::TcpConnection>>();auto zero_task=await_candidate_operation(zero_provider.connect(zero_endpoint.take()),zero_observation);assert(zero_observation->finished);{std::lock_guard lock(zero_observation->mutex);assert(zero_observation->completion->status()==vix::CompletionStatus::Failure&&zero_observation->completion->error().identity()==vix::network::invalid_port);}assert(zero_provider.shutdown());
  auto stopped_created=vix::network::Provider::create();assert(stopped_created);auto stopped_provider=stopped_created.take();assert(stopped_provider.shutdown());auto stopped_address=Address::parse("127.0.0.1");assert(stopped_address);auto stopped_endpoint=Endpoint::create(stopped_address.take(),1);assert(stopped_endpoint);auto stopped_observation=std::make_shared<AwaitObservation<vix::network::TcpConnection>>();auto stopped_task=await_candidate_operation(stopped_provider.connect(stopped_endpoint.take()),stopped_observation);assert(stopped_observation->finished);{std::lock_guard lock(stopped_observation->mutex);assert(stopped_observation->completion->status()==vix::CompletionStatus::Failure&&stopped_observation->completion->error().identity()==vix::network::provider_stopped);}
  static_assert(!std::is_copy_constructible_v<Operation<int>>);static_assert(std::is_move_constructible_v<Operation<int>>);
  std::uint32_t id{},gen{};auto packed=ProviderCore::encode_token(77,19);assert(ProviderCore::decode_token(packed,id,gen)&&id==77&&gen==19);assert(!ProviderCore::decode_token(0,id,gen));
  auto made=ProviderCore::create();assert(made);auto p=made.take();
  // Independent read-only and write-only registrations use real epoll readiness.
  int read_pipe[2];assert(pipe(read_pipe)==0);std::atomic<int> only_read{};
  auto read_only=p->register_descriptor(read_pipe[0],[&](std::uint32_t){++only_read;return false;},{});assert(read_only);assert(write(read_pipe[1],"r",1)==1);assert(wait_for(only_read,1));p->retire(read_only);close(read_pipe[0]);close(read_pipe[1]);
  int write_pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,write_pair)==0);std::atomic<int> only_write{};
  auto write_only=p->register_descriptor(write_pair[0],{},[&](std::uint32_t){++only_write;return false;});assert(write_only);assert(wait_for(only_write,1));p->retire(write_only);close(write_pair[0]);close(write_pair[1]);
  int fds[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,fds)==0);std::atomic<int> reads{},writes{};
  auto both=p->register_descriptor(fds[0],[&](std::uint32_t){++reads;return true;},[&](std::uint32_t){++writes;return true;});assert(both&&p->accepts(both));
  assert(wait_for(writes,1)); // native reactor writable notification
  assert(write(fds[1],"x",1)==1);assert(wait_for(reads,1)); // native reactor readable notification
  auto mods=p->reactor_control_count_for_test(ReactorControl::modify);assert(mods>=2); // one-shot readiness rearmed after each event
  // Deterministic directional completion fixture shares the reactor dispatcher.
  std::atomic<int> r{},w{};int second[2];assert(pipe(second)==0);auto directional=p->register_descriptor(second[0],[&](std::uint32_t){++r;return false;},[&](std::uint32_t){++w;return true;});assert(directional);
  assert(p->dispatch_for_test(directional,reactor_readable|reactor_writable));assert(r==1&&w==1);
  assert(p->dispatch_for_test(directional,reactor_writable));assert(r==1&&w==2); // read removed, write preserved
  p->retire(directional);close(second[0]);close(second[1]);
  std::atomic<int> r2{},w2{};int third[2];assert(pipe(third)==0);auto inverse=p->register_descriptor(third[0],[&](std::uint32_t){++r2;return true;},[&](std::uint32_t){++w2;return false;});assert(inverse);
  assert(p->dispatch_for_test(inverse,reactor_readable|reactor_writable));assert(r2==1&&w2==1);assert(p->dispatch_for_test(inverse,reactor_readable));assert(r2==2&&w2==1); // write removed, read preserved
  // Retired A is rejected after a real remove/close and a fresh B registration.
  p->retire(inverse);close(third[0]);close(third[1]);auto old=both;p->retire(old);close(fds[0]);close(fds[1]);
  int reused[2];assert(pipe(reused)==0);std::atomic<int> b{};auto fresh=p->register_descriptor(reused[0],[&](std::uint32_t){++b;return true;},{});assert(fresh);assert(!p->dispatch_for_test(old,reactor_readable));assert(b==0);assert(!p->accepts(old)&&p->accepts(fresh));
  assert(p->reactor_control_count_for_test(ReactorControl::add)>=6);assert(p->reactor_control_count_for_test(ReactorControl::remove)>=5);assert(p->reactor_mutations_owned_by_reactor_for_test());
  p->retire(fresh);close(reused[0]);close(reused[1]);p->add_operation();assert(!p->shutdown());p->finish_operation();assert(p->shutdown());

  // Phase 1B: retain every command payload until the one reactor consumer executes it.
  auto made2=ProviderCore::create();assert(made2);auto q=made2.take();
  constexpr int producers=8,per_producer=1500,total=producers*per_producer;
  struct StressState{std::unique_ptr<std::atomic<unsigned>[]>seen{new std::atomic<unsigned>[total]};std::atomic<int>executed{},entered{},release{},chained{};};auto state=std::make_shared<StressState>();for(int i=0;i<total;i++)state->seen[i]=0;
  assert(q->post_for_test([state]{state->entered=true;while(!state->release.load())std::this_thread::yield();}));for(int i=0;i<100&&!state->entered;i++)std::this_thread::sleep_for(std::chrono::milliseconds(10));assert(state->entered);
  std::vector<std::thread> workers;for(int pidx=0;pidx<producers;pidx++)workers.emplace_back([state,q,pidx]{for(int n=0;n<per_producer;n++){int sequence=pidx*per_producer+n;assert(q->post_for_test([state,sequence]{++state->seen[sequence];++state->executed;}));}});
  for(auto&worker:workers)worker.join();
  state->release=true;
  assert(wait_for(state->executed,total));
  for(int i=0;i<total;i++)assert(state->seen[i]==1);
  assert(q->wake_writes_for_test()>q->wake_events_for_test()); // blocked consumer forces eventfd coalescing
  auto wakes=q->wake_events_for_test();q->empty_wake_for_test();std::this_thread::sleep_for(std::chrono::milliseconds(20));assert(q->wake_events_for_test()>wakes); // empty wake is harmless
  // A command posted by the reactor is queued safely and receives a later wake.
  assert(q->post_for_test([state,q]{++state->chained;assert(q->post_for_test([state]{++state->chained;}));}));assert(wait_for(state->chained,2));
  // Concurrent descriptor requests remain serialized through the same queue.
  std::vector<int> descriptor_fds;std::vector<std::thread> descriptor_workers;for(int n=0;n<8;n++){int pair[2];assert(pipe(pair)==0);descriptor_fds.push_back(pair[0]);descriptor_fds.push_back(pair[1]);}
  for(int n=0;n<8;n++)descriptor_workers.emplace_back([&,n]{auto token=q->register_descriptor(descriptor_fds[n*2],true,false);assert(token);assert(q->rearm(token,true,false));q->retire(token);});
  for(auto&worker:descriptor_workers)worker.join();
  for(int fd:descriptor_fds)close(fd);
  assert(q->reactor_control_count_for_test(ReactorControl::add)>=8);assert(q->reactor_control_count_for_test(ReactorControl::modify)>=8);assert(q->reactor_control_count_for_test(ReactorControl::remove)>=8);assert(q->reactor_mutations_owned_by_reactor_for_test());
  // Phase 1C: absolute deadlines share the monotonic Standard clock and expire once.
  std::atomic<int> expired{};auto stale=q->add_deadline(vix::Deadline::after(vix::Duration::milliseconds(20)),[&]{expired+=100;});assert(stale&&q->invalidate_deadline(stale));
  auto first=q->add_deadline(vix::Deadline::after(vix::Duration::milliseconds(80)),[&]{expired+=1;});assert(first);std::this_thread::sleep_for(std::chrono::milliseconds(10));auto earlier=q->add_deadline(vix::Deadline::after(vix::Duration::milliseconds(15)),[&]{expired+=10;});assert(earlier);assert(wait_for(expired,10));assert(expired==10);assert(wait_for(expired,11));assert(expired==11);
  auto reached=q->add_deadline(vix::Deadline::at(vix::MonotonicClock::now()-vix::Duration::milliseconds(1)),[&]{expired+=1;});assert(reached);assert(wait_for(expired,12));
  std::atomic<int> simultaneous{};auto equal_boundary=vix::Deadline::after(vix::Duration::milliseconds(25));for(int n=0;n<64;n++)assert(q->add_deadline(equal_boundary,[&]{++simultaneous;}));assert(wait_for(simultaneous,64));assert(simultaneous==64);
  std::atomic<int> concurrent_expiry{};std::vector<std::thread> timer_producers;for(int producer=0;producer<8;producer++)timer_producers.emplace_back([q,&concurrent_expiry]{for(int n=0;n<100;n++)assert(q->add_deadline(vix::Deadline::after(vix::Duration::milliseconds(10)),[&concurrent_expiry]{++concurrent_expiry;}));});for(auto&producer:timer_producers)producer.join();assert(wait_for(concurrent_expiry,800));assert(concurrent_expiry==800);
  std::atomic<int> burst_expired{};
  int burst_invalidated{};
  for (int n = 0; n < 200; ++n)
  {
    auto token = q->add_deadline(vix::Deadline::after(vix::Duration::milliseconds(5)),
                                 [&] { ++burst_expired; });
    assert(token);
    if (q->invalidate_deadline(token))
      ++burst_invalidated;
  }
  assert(wait_for(burst_expired, 200 - burst_invalidated));
  assert(burst_expired == 200 - burst_invalidated);
  assert(q->live_deadlines_for_test() == 0);
  assert(q->shutdown());

  // The shutdown boundary rejects new work, while work accepted before it drains exactly once.
  struct StopState{std::atomic<bool>hold{},go{},shutdown_ok{};std::atomic<int>before_stop{};};auto stop_state=std::make_shared<StopState>();auto made3=ProviderCore::create();assert(made3);auto stopping=made3.take();assert(stopping->post_for_test([stop_state]{stop_state->hold=true;while(!stop_state->go.load())std::this_thread::yield();}));for(int i=0;i<100&&!stop_state->hold;i++)std::this_thread::sleep_for(std::chrono::milliseconds(10));assert(stop_state->hold);assert(stopping->post_for_test([stop_state]{++stop_state->before_stop;}));std::thread shutdown_thread([stopping,stop_state]{stop_state->shutdown_ok=bool(stopping->shutdown());});bool rejected=false;for(int i=0;i<100&&!rejected;i++){rejected=!stopping->post_for_test([]{});std::this_thread::sleep_for(std::chrono::milliseconds(1));}assert(rejected);stop_state->go=true;shutdown_thread.join();assert(stop_state->shutdown_ok&&stop_state->before_stop==1);assert(!stopping->post_for_test([]{}));
  auto made4=ProviderCore::create();assert(made4);auto deadline_shutdown=made4.take();std::atomic<int>after_shutdown{};assert(deadline_shutdown->add_deadline(vix::Deadline::after(vix::Duration::seconds(1)),[&]{++after_shutdown;}));assert(deadline_shutdown->shutdown());assert(after_shutdown==0);assert(!deadline_shutdown->add_deadline(vix::Deadline::after(vix::Duration::milliseconds(1)),[]{}));
  // Phase 1D deterministic handshake probes. Completion before commit cannot queue a resume.
  auto made5=ProviderCore::create();assert(made5);auto operations=made5.take();auto before=std::make_shared<OperationRecord<int>>(operations);before->begin(std::noop_coroutine());before->complete(vix::Completion<int>{7});assert(!before->commit_suspend());auto early=before->take_completion();assert(early.status()==vix::CompletionStatus::Success&&early.take()==7);
  auto after=std::make_shared<OperationRecord<void>>(operations);after->begin(std::noop_coroutine());assert(after->commit_suspend());after->complete(vix::Completion<void>::success());assert(wait_terminal(after));assert(after->take_completion().status()==vix::CompletionStatus::Success);
  auto move_only=std::make_shared<OperationRecord<std::unique_ptr<int>>>(operations);move_only->begin(std::noop_coroutine());move_only->complete(vix::Completion<std::unique_ptr<int>>{std::make_unique<int>(9)});assert(!move_only->commit_suspend());assert(*move_only->take_completion().take()==9);
  // Phase 1E: Standard cancellation callback only posts work; reactor owns completion.
  int directions[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,directions)==0);auto direction_token=operations->register_descriptor(directions[0],true,true);assert(direction_token);auto cancelled=std::make_shared<OperationRecord<void>>(operations);cancelled->bind_descriptor_direction(direction_token,true);cancelled->begin(std::noop_coroutine());assert(cancelled->commit_suspend());vix::CancellationSource source;cancelled->observe_cancellation(source.token());assert(source.request_cancel());assert(wait_terminal(cancelled));assert(!cancelled->native_access_allowed_for_test());assert(cancelled->take_completion().status()==vix::CompletionStatus::Cancelled);assert(operations->accepts(direction_token));assert(operations->rearm(direction_token,false,true));auto trace=cancelled->terminal_trace_for_test();assert(trace.size()==8&&trace[0]==OperationRecord<void>::TerminalEvent::readiness_revoked&&trace[4]==OperationRecord<void>::TerminalEvent::borrow_revoked&&trace[5]==OperationRecord<void>::TerminalEvent::completion_stored&&trace[6]==OperationRecord<void>::TerminalEvent::provider_released&&trace[7]==OperationRecord<void>::TerminalEvent::resume_queued);operations->retire(direction_token);close(directions[0]);close(directions[1]);
  auto timed=std::make_shared<OperationRecord<void>>(operations);timed->begin(std::noop_coroutine());assert(timed->commit_suspend());timed->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(2)));assert(wait_terminal(timed));assert(timed->take_completion().status()==vix::CompletionStatus::Failure);
  // Phase 2A.1a: a native descriptor belongs to the one terminal winner.
  // The private SyntheticResource stands in for the future public TCP resource.
  auto closed=[](int fd){errno=0;return fcntl(fd,F_GETFD)==-1&&errno==EBADF;};
  auto success_provider_made=ProviderCore::create();assert(success_provider_made);auto success_provider=success_provider_made.take();
  auto success_record=std::make_shared<OperationRecord<SyntheticResource>>(success_provider);int success_pipe[2];assert(pipe(success_pipe)==0);assert(success_record->adopt_native_for_test(native_socket_from_valid_descriptor(success_pipe[0])));success_record->begin(std::noop_coroutine());assert(success_record->commit_suspend());vix::CancellationSource late_success_cancel;success_record->observe_cancellation(late_success_cancel.token());success_record->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(2)));std::atomic<int>success_producer{};assert(success_record->try_complete_success_with([&](NativeSocket socket,ProviderResourceLease lease){assert(success_provider->active_operations_for_test()==1&&success_provider->active_resources_for_test()==1);++success_producer;return SyntheticResource{socket,std::move(lease)};}));assert(wait_terminal(success_record));assert(late_success_cancel.request_cancel());std::this_thread::sleep_for(std::chrono::milliseconds(4));assert(success_producer==1&&success_record->native_state_for_test()==NativeFd::State::transferred&&success_record->native_close_calls_for_test()==0);assert(success_provider->active_operations_for_test()==0&&success_provider->active_resources_for_test()==1);int transferred_fd{};{
    auto completion=success_record->take_completion();assert(completion.status()==vix::CompletionStatus::Success);auto resource=completion.take();transferred_fd=resource.native_fd_for_test();assert(fcntl(transferred_fd,F_GETFD)!=-1&&resource.close_calls_for_test()==0);assert(!success_provider->shutdown());
  }assert(closed(transferred_fd));assert(success_provider->active_resources_for_test()==0);assert(success_provider->shutdown());close(success_pipe[1]);
  auto non_success_provider_made=ProviderCore::create();assert(non_success_provider_made);auto non_success_provider=non_success_provider_made.take();
  auto failed_native=std::make_shared<OperationRecord<SyntheticResource>>(non_success_provider);int failed_pipe[2];assert(pipe(failed_pipe)==0);assert(failed_native->adopt_native_for_test(native_socket_from_valid_descriptor(failed_pipe[0])));failed_native->begin(std::noop_coroutine());assert(failed_native->commit_suspend());failed_native->complete(vix::Completion<SyntheticResource>{vix::Error{timed_out,"synthetic failure"}});assert(wait_terminal(failed_native));assert(failed_native->take_completion().status()==vix::CompletionStatus::Failure&&failed_native->native_state_for_test()==NativeFd::State::released&&failed_native->native_close_calls_for_test()==1&&closed(failed_pipe[0])&&non_success_provider->active_resources_for_test()==0);close(failed_pipe[1]);
  auto cancelled_native=std::make_shared<OperationRecord<SyntheticResource>>(non_success_provider);int cancelled_pipe[2];assert(pipe(cancelled_pipe)==0);assert(cancelled_native->adopt_native_for_test(native_socket_from_valid_descriptor(cancelled_pipe[0])));cancelled_native->begin(std::noop_coroutine());assert(cancelled_native->commit_suspend());vix::CancellationSource native_cancel;cancelled_native->observe_cancellation(native_cancel.token());assert(native_cancel.request_cancel());assert(wait_terminal(cancelled_native));assert(cancelled_native->take_completion().status()==vix::CompletionStatus::Cancelled&&cancelled_native->native_close_calls_for_test()==1&&closed(cancelled_pipe[0]));close(cancelled_pipe[1]);
  auto deadline_native=std::make_shared<OperationRecord<SyntheticResource>>(non_success_provider);int deadline_pipe[2];assert(pipe(deadline_pipe)==0);assert(deadline_native->adopt_native_for_test(native_socket_from_valid_descriptor(deadline_pipe[0])));deadline_native->begin(std::noop_coroutine());assert(deadline_native->commit_suspend());deadline_native->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(2)));assert(wait_terminal(deadline_native));assert(deadline_native->take_completion().status()==vix::CompletionStatus::Failure&&deadline_native->native_close_calls_for_test()==1&&closed(deadline_pipe[0]));close(deadline_pipe[1]);
  // A losing success producer is never invoked and cannot transfer or revive a released fd.
  auto cancel_wins=std::make_shared<OperationRecord<SyntheticResource>>(non_success_provider);int cancel_wins_pipe[2];assert(pipe(cancel_wins_pipe)==0);assert(cancel_wins->adopt_native_for_test(native_socket_from_valid_descriptor(cancel_wins_pipe[0])));cancel_wins->begin(std::noop_coroutine());assert(cancel_wins->commit_suspend());vix::CancellationSource cancel_wins_source;cancel_wins->observe_cancellation(cancel_wins_source.token());assert(cancel_wins_source.request_cancel());assert(wait_terminal(cancel_wins));std::atomic<int>losing_producer{};assert(!cancel_wins->try_complete_success_with([&](NativeSocket socket,ProviderResourceLease lease){++losing_producer;return SyntheticResource{socket,std::move(lease)};}));assert(losing_producer==0&&cancel_wins->native_state_for_test()==NativeFd::State::released&&cancel_wins->native_close_calls_for_test()==1);close(cancel_wins_pipe[1]);
  auto deadline_wins=std::make_shared<OperationRecord<SyntheticResource>>(non_success_provider);int deadline_wins_pipe[2];assert(pipe(deadline_wins_pipe)==0);assert(deadline_wins->adopt_native_for_test(native_socket_from_valid_descriptor(deadline_wins_pipe[0])));deadline_wins->begin(std::noop_coroutine());assert(deadline_wins->commit_suspend());deadline_wins->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(2)));assert(wait_terminal(deadline_wins));assert(!deadline_wins->try_complete_success_with([&](NativeSocket socket,ProviderResourceLease lease){++losing_producer;return SyntheticResource{socket,std::move(lease)};}));assert(losing_producer==0&&deadline_wins->native_state_for_test()==NativeFd::State::released&&deadline_wins->native_close_calls_for_test()==1);close(deadline_wins_pipe[1]);
  assert(non_success_provider->active_operations_for_test()==0&&non_success_provider->active_resources_for_test()==0);assert(non_success_provider->shutdown());
  // Every terminal source releases only its owning direction; the opposite uses the real reactor dispatcher.
  auto directional_case=[&](bool remove_read,int source_kind){int pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);std::atomic<int>survived{};auto token=operations->register_descriptor(pair[0],[&](std::uint32_t){++survived;return true;},[&](std::uint32_t){++survived;return true;});assert(token);auto record=std::make_shared<OperationRecord<void>>(operations);record->bind_descriptor_direction(token,remove_read);record->begin(std::noop_coroutine());assert(record->commit_suspend());vix::CancellationSource cancel;if(source_kind==0)assert(operations->post([record]{record->complete(vix::Completion<void>::success());}));else if(source_kind==1)assert(operations->post([record]{record->complete(vix::Completion<void>{vix::Error{timed_out,"mock failure"}});}));else if(source_kind==2){record->observe_cancellation(cancel.token());assert(cancel.request_cancel());}else record->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(2)));assert(wait_terminal(record));auto completion=record->take_completion();if(source_kind==0)assert(completion.status()==vix::CompletionStatus::Success);else if(source_kind==2)assert(completion.status()==vix::CompletionStatus::Cancelled);else assert(completion.status()==vix::CompletionStatus::Failure);assert(operations->accepts(token));assert(operations->dispatch_for_test(token,remove_read?reactor_writable:reactor_readable));assert(survived>0);operations->retire(token);close(pair[0]);close(pair[1]);};
  for(int source_kind=0;source_kind<4;source_kind++){directional_case(true,source_kind);directional_case(false,source_kind);}
  // Deterministic reactor-observation precedence: all facts are published while evaluation is held.
  auto precedence=[&](int native_kind,bool cancel_fact,bool deadline_fact,vix::CompletionStatus expected,bool native_last=false){auto record=std::make_shared<OperationRecord<void>>(operations);record->begin(std::noop_coroutine());assert(record->commit_suspend());record->hold_evaluation_for_test(true);if(!native_last&&native_kind==1)record->publish_native_for_test(vix::Completion<void>::success());if(!native_last&&native_kind==2)record->publish_native_for_test(vix::Completion<void>{vix::Error{timed_out,"native failure"}});if(cancel_fact)record->publish_cancellation_for_test();if(deadline_fact)record->publish_deadline_for_test();if(native_last&&native_kind==1)record->publish_native_for_test(vix::Completion<void>::success());if(native_last&&native_kind==2)record->publish_native_for_test(vix::Completion<void>{vix::Error{timed_out,"native failure"}});record->release_evaluation_for_test();assert(wait_terminal(record));assert(record->take_completion().status()==expected);auto events=record->terminal_trace_for_test();assert(events.size()==8&&events[0]==OperationRecord<void>::TerminalEvent::readiness_revoked&&events[1]==OperationRecord<void>::TerminalEvent::deadline_invalidated&&events[2]==OperationRecord<void>::TerminalEvent::slot_released&&events[3]==OperationRecord<void>::TerminalEvent::cancellation_released&&events[4]==OperationRecord<void>::TerminalEvent::borrow_revoked&&events[5]==OperationRecord<void>::TerminalEvent::completion_stored&&events[6]==OperationRecord<void>::TerminalEvent::provider_released&&events[7]==OperationRecord<void>::TerminalEvent::resume_queued&&!record->native_access_allowed_for_test());record->publish_cancellation_for_test();record->publish_deadline_for_test();record->publish_native_for_test(vix::Completion<void>::success());assert(record->terminal_trace_for_test()==events&&!record->native_access_allowed_for_test());};
  precedence(1,true,false,vix::CompletionStatus::Success);precedence(2,true,false,vix::CompletionStatus::Failure);precedence(1,false,true,vix::CompletionStatus::Success);precedence(2,false,true,vix::CompletionStatus::Failure);precedence(0,true,true,vix::CompletionStatus::Cancelled);
  // Publication order does not override reactor observation precedence: native remains first.
  precedence(1,true,true,vix::CompletionStatus::Success);precedence(1,true,false,vix::CompletionStatus::Success,true);precedence(2,true,false,vix::CompletionStatus::Failure,true);precedence(1,false,true,vix::CompletionStatus::Success,true);precedence(2,false,true,vix::CompletionStatus::Failure,true);
  // Standard registration callback publishes while held; native evaluation later owns the winner.
  auto registration_race=std::make_shared<OperationRecord<void>>(operations);registration_race->begin(std::noop_coroutine());assert(registration_race->commit_suspend());registration_race->hold_evaluation_for_test(true);vix::CancellationSource registration_source;registration_race->observe_cancellation(registration_source.token());assert(registration_source.request_cancel());registration_race->publish_native_for_test(vix::Completion<void>::success());registration_race->release_evaluation_for_test();assert(wait_terminal(registration_race));assert(registration_race->take_completion().status()==vix::CompletionStatus::Success);assert(registration_race->terminal_trace_for_test().size()==8&&!registration_race->native_access_allowed_for_test());
  // Contender stress: held evaluation makes every iteration observe all published sources together.
  for(int iteration=0;iteration<64;iteration++){auto record=std::make_shared<OperationRecord<void>>(operations);record->begin(std::noop_coroutine());assert(record->commit_suspend());record->hold_evaluation_for_test(true);if(iteration%2)record->publish_native_for_test(vix::Completion<void>::success());else record->publish_native_for_test(vix::Completion<void>{vix::Error{timed_out,"stress failure"}});record->publish_cancellation_for_test();record->publish_deadline_for_test();record->release_evaluation_for_test();assert(wait_terminal(record));assert(record->take_completion().status()!=vix::CompletionStatus::Cancelled);assert(record->terminal_trace_for_test().size()==8);}
  // Phase 1F: compose the existing engine pieces under one Provider.  Each
  // descriptor has independently-owned read/write records; native facts,
  // Standard cancellation, and real Deadline callbacks all contend through
  // the same reactor-side evaluator while unrelated producers pressure the
  // MPSC queue.
  constexpr int integrated_descriptors=24;
  struct IntegratedDescriptor { int local{}; int peer{}; std::uint64_t token{}; };
  std::vector<IntegratedDescriptor> integrated_fds;
  std::vector<std::shared_ptr<OperationRecord<void>>> integrated_records;
  std::vector<std::unique_ptr<vix::CancellationSource>> integrated_cancellations;
  integrated_fds.reserve(integrated_descriptors);integrated_records.reserve(integrated_descriptors*2);
  for(int n=0;n<integrated_descriptors;n++){
    int pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
    auto token=operations->register_descriptor(pair[0],true,true);assert(token);
    integrated_fds.push_back({pair[0],pair[1],token});
    for(int direction=0;direction<2;direction++){
      auto record=std::make_shared<OperationRecord<void>>(operations);
      record->bind_descriptor_direction(token,direction==0);record->begin(std::noop_coroutine());assert(record->commit_suspend());
      record->hold_evaluation_for_test(true);integrated_records.push_back(record);
    }
  }
  assert(operations->active_operations_for_test()==integrated_records.size());
  // A genuine pending Provider dependency prevents shutdown but does not stop its reactor.
  assert(!operations->shutdown());
  std::atomic<int> integrated_commands{};
  std::vector<std::thread> integrated_producers;
  for(int producer=0;producer<4;producer++)integrated_producers.emplace_back([operations,&integrated_commands]{for(int n=0;n<100;n++)assert(operations->post_for_test([&integrated_commands]{++integrated_commands;}));});
  for(auto& producer:integrated_producers)producer.join();
  assert(wait_for(integrated_commands,400));
  for(std::size_t n=0;n<integrated_records.size();n++){
    auto& record=integrated_records[n];
    switch(n%4){
      case 0: record->publish_native_for_test(vix::Completion<void>::success()); break;
      case 1: record->publish_native_for_test(vix::Completion<void>{vix::Error{timed_out,"integrated native failure"}}); break;
      case 2: {
        auto cancellation=std::make_unique<vix::CancellationSource>();record->observe_cancellation(cancellation->token());assert(cancellation->request_cancel());integrated_cancellations.push_back(std::move(cancellation));break;
      }
      default: record->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(2))); break;
    }
  }
  for(auto& record:integrated_records)record->release_evaluation_for_test();
  for(auto& record:integrated_records){assert(wait_terminal(record));auto completion=record->take_completion();assert(completion.status()==vix::CompletionStatus::Success||completion.status()==vix::CompletionStatus::Failure||completion.status()==vix::CompletionStatus::Cancelled);assert(record->terminal_trace_for_test().size()==8&&!record->native_access_allowed_for_test());}
  for(int i=0;i<200&&operations->active_operations_for_test()!=0;i++)std::this_thread::sleep_for(std::chrono::milliseconds(1));
  assert(operations->active_operations_for_test()==0);
  // Releasing both operation-owned directions retires the registration; the
  // old token must not remain accepted or leave stale reactor state behind.
  for(const auto& descriptor:integrated_fds){assert(!operations->accepts(descriptor.token));close(descriptor.local);close(descriptor.peer);}assert(operations->live_descriptor_registrations_for_test()==0);
  // Idle is a reactor-side epoll_wait generation, not an elapsed-time guess:
  // prove empty wake and ordinary command wake both return to a blocking wait.
  auto idle_before_empty=operations->idle_generation_for_test();operations->empty_wake_for_test();assert(operations->wait_for_idle_after_for_test(idle_before_empty));
  std::atomic<int>idle_wake_command{};auto idle_before_command=operations->idle_generation_for_test();assert(operations->post_for_test([&]{++idle_wake_command;}));assert(wait_for(idle_wake_command,1));assert(operations->wait_for_idle_after_for_test(idle_before_command));assert(operations->maximum_consecutive_zero_waits_for_test()<=1);
  // Phase 1F coroutine population: these use the real Operation<T> awaiter,
  // not direct OperationRecord consumption.  The observation checks the
  // Provider count from inside await_resume's continuation.
  auto wait_await=[](const auto& observation){for(int i=0;i<200;i++){if(observation->finished.load())return true;std::this_thread::sleep_for(std::chrono::milliseconds(1));}return false;};
  auto immediate_observation=std::make_shared<AwaitObservation<int>>();
  auto immediate_task=await_operation(Operation<int>{operations,[](auto record){record->complete(vix::Completion<int>{17});}},immediate_observation,operations);
  assert(immediate_observation->finished&&immediate_observation->resumes==1&&immediate_observation->released_before_resume);{std::lock_guard lock(immediate_observation->mutex);assert(immediate_observation->completion->take()==17);}
  auto void_observation=std::make_shared<AwaitObservation<void>>();auto void_task=await_operation(Operation<void>{operations,[](auto record){record->publish_native_for_test(vix::Completion<void>::success());}},void_observation,operations);assert(wait_await(void_observation));assert(void_observation->resumes==1&&void_observation->released_before_resume);{std::lock_guard lock(void_observation->mutex);assert(void_observation->completion->status()==vix::CompletionStatus::Success);}
  auto failure_observation=std::make_shared<AwaitObservation<int>>();auto failure_task=await_operation(Operation<int>{operations,[](auto record){record->publish_native_for_test(vix::Completion<int>{vix::Error{timed_out,"await failure"}});}},failure_observation,operations);assert(wait_await(failure_observation));assert(failure_observation->resumes==1&&failure_observation->released_before_resume);{std::lock_guard lock(failure_observation->mutex);assert(failure_observation->completion->status()==vix::CompletionStatus::Failure);}
  auto payload_observation=std::make_shared<AwaitObservation<std::unique_ptr<int>>>();auto payload_task=await_operation(Operation<std::unique_ptr<int>>{operations,[](auto record){record->publish_native_for_test(vix::Completion<std::unique_ptr<int>>{std::make_unique<int>(23)});}},payload_observation,operations);assert(wait_await(payload_observation));assert(payload_observation->resumes==1&&payload_observation->released_before_resume);{std::lock_guard lock(payload_observation->mutex);assert(*payload_observation->completion->take()==23);}
  vix::CancellationSource await_cancel_source;auto cancelled_observation=std::make_shared<AwaitObservation<void>>();auto cancelled_task=await_operation(Operation<void>{operations,[&](auto record){record->observe_cancellation(await_cancel_source.token());}},cancelled_observation,operations);assert(await_cancel_source.request_cancel());assert(wait_await(cancelled_observation));{std::lock_guard lock(cancelled_observation->mutex);assert(cancelled_observation->completion->status()==vix::CompletionStatus::Cancelled);}assert(cancelled_observation->released_before_resume);
  auto deadline_observation=std::make_shared<AwaitObservation<void>>();auto deadline_task=await_operation(Operation<void>{operations,[](auto record){record->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(2)));}},deadline_observation,operations);assert(wait_await(deadline_observation));{std::lock_guard lock(deadline_observation->mutex);assert(deadline_observation->completion->status()==vix::CompletionStatus::Failure);}assert(deadline_observation->released_before_resume);
  // The worker gate turns an actual queued continuation into the Phase 1D
  // queued->abandoned path while this integrated Provider remains live.
  Continuations::hold_for_test(true);
  auto abandoned_observation = std::make_shared<AwaitObservation<void>>();
  std::shared_ptr<OperationRecord<void>> abandoned_record;
  auto abandoned_task = std::make_unique<AwaitHarness<void>>(
      await_operation(Operation<void>{operations, [&](auto record) {
                                   abandoned_record = record;
                                   record->publish_native_for_test(
                                       vix::Completion<void>::success());
                                 }}, abandoned_observation, operations));
  // The native result was queued before this fence. Wait for the reactor to
  // process both commands before abandoning the queued continuation.
  std::mutex reactor_fence_mutex;
  std::condition_variable reactor_fence_changed;
  bool reactor_fence_done{};
  assert(operations->post_for_test([&] {
    {
      std::lock_guard lock(reactor_fence_mutex);
      reactor_fence_done = true;
    }
    reactor_fence_changed.notify_one();
  }));
  {
    std::unique_lock lock(reactor_fence_mutex);
    assert(reactor_fence_changed.wait_for(
        lock, std::chrono::seconds(5), [&] { return reactor_fence_done; }));
  }
  assert(wait_terminal(abandoned_record));
  abandoned_task->abandon_while_continuation_held_for_test();
  abandoned_task.reset();
  Continuations::hold_for_test(false);
  std::atomic<int> continuation_fence{};
  Continuations::enqueue([&] { ++continuation_fence; });
  assert(wait_for(continuation_fence, 1));
  assert(!abandoned_observation->finished &&
         operations->active_operations_for_test() == 0);
  for(int i=0;i<100&&operations->active_operations_for_test()!=0;i++)std::this_thread::sleep_for(std::chrono::milliseconds(1));
  assert(operations->active_operations_for_test()==0);
  assert(operations->shutdown());
  // Phase 1F lifecycle and fd-token churn.  Old tokens are injected after
  // real DEL/close/new-ADD; each new registration must remain independent.
  for(int cycle=0;cycle<10;cycle++){
    auto made_cycle=ProviderCore::create();assert(made_cycle);auto provider=made_cycle.take();
    for(int churn=0;churn<8;churn++){
      int old_pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,old_pair)==0);auto old_token=provider->register_descriptor(old_pair[0],true,true);assert(old_token&&provider->live_descriptor_registrations_for_test()==1);
      auto pending=std::make_shared<OperationRecord<void>>(provider);pending->bind_descriptor_direction(old_token,churn%2==0);pending->begin(std::noop_coroutine());assert(pending->commit_suspend());assert(!provider->shutdown());
      vix::CancellationSource cycle_source;
      if(churn%4==0)pending->publish_native_for_test(vix::Completion<void>::success());else if(churn%4==1)pending->publish_native_for_test(vix::Completion<void>{vix::Error{timed_out,"cycle failure"}});else if(churn%4==2){pending->observe_cancellation(cycle_source.token());assert(cycle_source.request_cancel());}else pending->observe_deadline(vix::Deadline::after(vix::Duration::milliseconds(1)));
      assert(wait_terminal(pending));assert(pending->terminal_trace_for_test().size()==8);(void)pending->take_completion();provider->retire(old_token);assert(provider->live_descriptor_registrations_for_test()==0);const int old_fd=old_pair[0];close(old_pair[0]);close(old_pair[1]);
      int new_pair[2];assert(socketpair(AF_UNIX,SOCK_STREAM,0,new_pair)==0);std::atomic<int>new_dispatch{};auto new_token=provider->register_descriptor(new_pair[0],[&](std::uint32_t){++new_dispatch;return true;},[&](std::uint32_t){++new_dispatch;return true;});assert(new_token&&provider->live_descriptor_registrations_for_test()==1);assert(!provider->dispatch_for_test(old_token,reactor_readable|reactor_writable));assert(provider->dispatch_for_test(new_token,reactor_readable|reactor_writable));assert(new_dispatch>0);if(new_pair[0]==old_fd)assert(new_token!=old_token);provider->retire(new_token);assert(provider->live_descriptor_registrations_for_test()==0);close(new_pair[0]);close(new_pair[1]);
    }
    assert(provider->active_operations_for_test()==0&&provider->live_deadlines_for_test()==0&&provider->live_descriptor_registrations_for_test()==0);assert(provider->shutdown());provider.reset();
  }
  // A terminal record has detached its Provider dependency; ordinary scope
  // destruction is therefore the safe fallback shutdown path.
  auto normal_made=ProviderCore::create();assert(normal_made);auto normal_provider=normal_made.take();auto normal_record=std::make_shared<OperationRecord<void>>(normal_provider);normal_record->begin(std::noop_coroutine());assert(normal_record->commit_suspend());normal_record->publish_native_for_test(vix::Completion<void>::success());assert(wait_terminal(normal_record));assert(normal_provider->active_operations_for_test()==0);normal_provider.reset();
  return 0;
}
