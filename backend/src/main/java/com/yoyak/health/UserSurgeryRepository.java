package com.yoyak.health;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface UserSurgeryRepository extends JpaRepository<UserSurgery, Long> {

    List<UserSurgery> findAllByDeviceUserId(Long deviceUserId);

    // 통째로 바꾸기 전에 DELETE 한 번으로 지운다. 이름으로 만든 deleteBy는 INSERT 뒤에 DELETE를 보내 UNIQUE에 걸릴 수 있다
    @Modifying(flushAutomatically = true)
    @Query("delete from UserSurgery e where e.deviceUser.id = :deviceUserId")
    void deleteAllByDeviceUserId(@Param("deviceUserId") Long deviceUserId);
}
